"""
Retouche une image d'après une consigne, avec FLUX.2 Klein 9B dans ComfyUI (même modèle qu'UltraTex).

    python retoucher_image.py <image> <sortie.png> --consigne "<consigne en anglais>" [--graine 1] [--variantes 1]
                              [--rapide] [--megapixels 1.0]

Usage type (Grisou) : une capture du jeu où des mannequins tiennent la place de personnages ; la consigne demande de
les repeindre en gens d'une époque sans toucher au décor, avant d'animer l'image (generer_video.py).

Le serveur ComfyUI doit tourner (Lancer-serveur.bat) sur 127.0.0.1:8188. Bibliothèque standard seulement.
Demande l'encodeur de texte de FLUX.2 Klein, `text_encoders/qwen_3_8b_fp8mixed.safetensors` (8,7 Go,
Comfy-Org/flux2-klein-9B) : UltraTex s'en passe (il part d'un prompt vide précalculé), pas la retouche.

Graphe écrit à la main d'après le gabarit « image_flux2_klein_image_edit_9b_base » livré avec ComfyUI : l'image est
ramenée à environ 1 mégapixel, encodée et donnée en référence (ReferenceLatent) au texte positif comme au négatif
vide ; l'image produite garde les proportions de la source. Deux réglages :
- par défaut, le modèle de base : 20 pas, guidage 5 (plus fidèle à la consigne, plus lent) ;
- --rapide : la LoRA de distillation d'UltraTex par-dessus, 4 pas, guidage 1 (réglage du gabarit « distilled »).
Les fichiers du modèle sont ceux d'UltraTex (int8 et VAE en fp32), pas ceux nommés dans le gabarit.
"""
import argparse
import glob
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generer_video import appel, envoyer_image  # noqa: E402  (même serveur, même dépôt d'image)

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIES_COMFY = os.path.join(ICI, "ComfyUI_windows_portable", "ComfyUI", "output")
MODELE = "flux-2-klein-base-9b_int8_convrot.safetensors"
DISTILLATION = "flux-2-klein-9b_distill_lora_avg_rank_345_bf16.safetensors"
ENCODEUR = "qwen_3_8b_fp8mixed.safetensors"
VAE = "ultratex_flux2_vae_fp32.safetensors"


def graphe(image, consigne, graine, rapide, megapixels, prefixe):
    pas, guidage = (4, 1.0) if rapide else (20, 5.0)
    modele = ["1", 0]
    noeuds = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": MODELE, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": ENCODEUR, "type": "flux2", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": VAE}},
        "4": {"class_type": "LoadImage", "inputs": {"image": image}},
        "5": {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["4", 0], "upscale_method": "lanczos",
                                                                 "megapixels": megapixels, "resolution_steps": 1}},
        "6": {"class_type": "GetImageSize", "inputs": {"image": ["5", 0]}},
        "7": {"class_type": "VAEEncode", "inputs": {"pixels": ["5", 0], "vae": ["3", 0]}},
        "8": {"class_type": "CLIPTextEncode", "inputs": {"text": consigne, "clip": ["2", 0]}},
        "9": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["2", 0]}},
        # L'image source est donnée en référence au positif comme au négatif : le guidage ne joue que sur la consigne.
        "10": {"class_type": "ReferenceLatent", "inputs": {"conditioning": ["8", 0], "latent": ["7", 0]}},
        "11": {"class_type": "ReferenceLatent", "inputs": {"conditioning": ["9", 0], "latent": ["7", 0]}},
        "13": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": ["6", 0], "height": ["6", 1], "batch_size": 1}},
        "14": {"class_type": "Flux2Scheduler", "inputs": {"steps": pas, "width": ["6", 0], "height": ["6", 1]}},
        "15": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "16": {"class_type": "RandomNoise", "inputs": {"noise_seed": graine}},
        "18": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["16", 0], "guider": ["17", 0], "sampler": ["15", 0],
                                                                 "sigmas": ["14", 0], "latent_image": ["13", 0]}},
        "19": {"class_type": "VAEDecode", "inputs": {"samples": ["18", 0], "vae": ["3", 0]}},
        "20": {"class_type": "SaveImage", "inputs": {"images": ["19", 0], "filename_prefix": prefixe}},
    }
    if rapide:
        noeuds["12"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": DISTILLATION,
                                                                       "strength_model": 1.0}}
        modele = ["12", 0]
    noeuds["17"] = {"class_type": "CFGGuider", "inputs": {"model": modele, "positive": ["10", 0], "negative": ["11", 0],
                                                          "cfg": guidage}}
    return noeuds


def main():
    lecteur = argparse.ArgumentParser()
    lecteur.add_argument("image")
    lecteur.add_argument("sortie")
    lecteur.add_argument("--consigne", required=True)
    lecteur.add_argument("--graine", type=int, default=1)
    lecteur.add_argument("--variantes", type=int, default=1)
    lecteur.add_argument("--rapide", action="store_true", help="LoRA de distillation : 4 pas au lieu de 20")
    lecteur.add_argument("--megapixels", type=float, default=1.0)
    lecteur.add_argument("--voir", action="store_true", help="afficher et vérifier le graphe sans rien calculer")
    options = lecteur.parse_args()

    if options.voir:
        from generer_video import verifier_graphe
        noeuds = graphe("video/<image>", options.consigne, options.graine, options.rapide, options.megapixels, "retouche/<p>")
        print(json.dumps(noeuds, ensure_ascii=False, indent=1))
        return 0 if verifier_graphe(noeuds) else 1
    try:
        appel("/system_stats")
    except (urllib.error.URLError, OSError):
        sys.exit("ComfyUI ne répond pas : lancer Lancer-serveur.bat")

    racine, extension = os.path.splitext(options.sortie)
    os.makedirs(os.path.dirname(os.path.abspath(options.sortie)), exist_ok=True)
    nom_image = envoyer_image(options.image)
    for numero in range(options.variantes):
        prefixe = "retouche/" + uuid.uuid4().hex[:8]
        debut = time.time()
        reponse = appel("/prompt", {"prompt": graphe(nom_image, options.consigne, options.graine + numero, options.rapide,
                                                     options.megapixels, prefixe), "client_id": uuid.uuid4().hex})
        if reponse.get("node_errors"):
            sys.exit("graphe refusé : " + json.dumps(reponse["node_errors"], ensure_ascii=False)[:2000])
        identifiant = reponse["prompt_id"]
        while True:
            time.sleep(2)
            historique = appel("/history/" + identifiant)
            if identifiant in historique:
                break
        etat = historique[identifiant].get("status", {})
        if etat.get("status_str") != "success":
            sys.exit("échec : " + json.dumps(etat, ensure_ascii=False)[:3000])
        produits = glob.glob(os.path.join(SORTIES_COMFY, prefixe + "*.png"))
        if not produits:
            sys.exit("aucune image dans la sortie")
        cible = options.sortie if options.variantes == 1 else "%s_%02d%s" % (racine, numero + 1, extension or ".png")
        shutil.move(produits[0], cible)
        print("%s : graine %d, faite en %.0f s" % (cible, options.graine + numero, time.time() - debut))
    return 0


if __name__ == "__main__":
    sys.exit(main())
