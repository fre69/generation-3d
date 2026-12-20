"""
Fabrique des clips vidéo à partir d'une image et d'une description, avec Wan 2.2 I2V A14B (GGUF) dans ComfyUI.

    python generer_video.py <image> <sortie.mp4> --prompt "<description en anglais>" [--graine 1] [--variantes 1]
    python generer_video.py --file <plan.json> [--dossier <sorties>]
    options communes : [--largeur 832] [--hauteur 480] [--images 81] [--pas 20] [--voir]

Le serveur ComfyUI doit tourner (Lancer-serveur.bat) sur 127.0.0.1:8188, **seul sur la carte graphique**, et
avoir été lancé après l'installation du nœud ComfyUI-GGUF. Bibliothèque standard seulement.

Pensé pour tourner la nuit : avec --file, une file de plans (un plan = une image de départ, une description,
plusieurs graines) se déroule clip après clip ; un clip déjà fait est sauté, si bien qu'une file interrompue se
relance telle quelle. Un clip raté est noté et la file continue. Chaque clip est consigné avec sa durée de calcul
dans journal.txt, à côté des vidéos ; à la fin, ComfyUI rend la mémoire (POST /free).

Fichier de file (JSON, chemins relatifs au fichier) :
    {"reglages": {"largeur": 640, "hauteur": 480, "images": 81},
     "negatif": "(facultatif : remplace le prompt négatif de Wan pour toute la file)",
     "plans": [{"nom": "01_chevalement", "image": "images/chevalement.png",
                "prompt": "...", "negatif": "(facultatif)", "graines": [1, 2, 3]}]}
Un plan peut redéfinir n'importe quel réglage pour lui seul ("pas": 30…).

Le graphe est écrit ici à la main d'après le gabarit « video_wan2_2_14B_i2v » livré avec ComfyUI, avec trois
différences : les deux experts sont lus en GGUF (« Unet Loader (GGUF) » du nœud ComfyUI-GGUF) ; pas de LoRA
d'accélération à 4 pas (lightx2v), donc le réglage complet de Wan : 20 pas, guidage 3,5, décalage 8, relais
d'un expert à l'autre à mi-chemin ; le prompt négatif d'origine, en chinois, est gardé tel quel (c'est la langue
de l'entraînement de Wan pour ce champ).
"""
import argparse
import glob
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

SERVEUR = "http://127.0.0.1:8188"
ICI = os.path.dirname(os.path.abspath(__file__))
SORTIES_COMFY = os.path.join(ICI, "ComfyUI_windows_portable", "ComfyUI", "output")

EXPERT_DEBUT = "Wan2.2-I2V-A14B-HighNoise-Q5_K_M.gguf"   # pose composition et mouvement (bruit fort)
EXPERT_FIN = "Wan2.2-I2V-A14B-LowNoise-Q5_K_M.gguf"      # affine les détails (bruit faible)
ENCODEUR = "umt5_xxl_fp8_e4m3fn_scaled.safetensors"
VAE = "wan_2.1_vae.safetensors"

# Prompt négatif du gabarit officiel (couleurs criardes, surexposition, image figée, flou, sous-titres, mains
# et visages ratés, membres en trop, fond encombré, foule, marche à reculons…).
NEGATIF_WAN = ("色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，"
               "JPEG压缩残留，丑陋的，残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，"
               "手指融合，静止不动的画面，杂乱的背景，三条腿，背景人很多，倒着走")

REGLAGES = {
    "largeur": 832, "hauteur": 480,   # 480p de Wan ; multiples de 16
    "images": 81,                     # 4n + 1 ; 81 images à 16 par seconde = 5 s
    "fps": 16,                        # cadence d'entraînement de Wan 2.2 14B
    "pas": 20, "relais": 10,          # pas en tout, et pas où l'expert de fin prend la main
    "guidage": 3.5, "decalage": 8.0,  # cfg et shift (ModelSamplingSD3) du réglage complet
    "echantillonneur": "euler", "planificateur": "simple",
}


def appel(chemin, donnees=None, delai=60):
    requete = urllib.request.Request(SERVEUR + chemin)
    if donnees is not None:
        requete.data = json.dumps(donnees).encode("utf-8")
        requete.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(requete, timeout=delai) as reponse:
        texte = reponse.read().decode("utf-8")
    # /free répond 200 sans corps : pas de JSON à lire (plantait en fin de file, 20/12/2026).
    return json.loads(texte) if texte.strip() else None


def envoyer_image(chemin):
    """Dépose l'image de départ dans input/video/ de ComfyUI ; le nom suit le contenu (pas de doublon)."""
    with open(chemin, "rb") as fichier:
        contenu = fichier.read()
    nom = hashlib.sha1(contenu).hexdigest()[:16] + os.path.splitext(chemin)[1].lower()
    borne = uuid.uuid4().hex
    corps = b"".join([
        b"--%s\r\nContent-Disposition: form-data; name=\"image\"; filename=\"%s\"\r\n"
        b"Content-Type: application/octet-stream\r\n\r\n" % (borne.encode(), nom.encode()), contenu, b"\r\n",
        b"--%s\r\nContent-Disposition: form-data; name=\"subfolder\"\r\n\r\nvideo\r\n" % borne.encode(),
        b"--%s\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n" % borne.encode(),
        b"--%s--\r\n" % borne.encode(),
    ])
    requete = urllib.request.Request(SERVEUR + "/upload/image", data=corps)
    requete.add_header("Content-Type", "multipart/form-data; boundary=" + borne)
    with urllib.request.urlopen(requete, timeout=60) as reponse:
        retour = json.loads(reponse.read().decode("utf-8"))
    return (retour["subfolder"] + "/" if retour.get("subfolder") else "") + retour["name"]


def graphe(image, prompt, negatif, graine, r, prefixe):
    """Graphe au format de l'API de ComfyUI. r : réglages du clip."""
    echantillonneur = {"cfg": r["guidage"], "sampler_name": r["echantillonneur"], "scheduler": r["planificateur"],
                       "steps": r["pas"], "positive": ["7", 0], "negative": ["7", 1]}
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": EXPERT_DEBUT}},
        "2": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": EXPERT_FIN}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": ENCODEUR, "type": "wan", "device": "default"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": VAE}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["3", 0]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": negatif, "clip": ["3", 0]}},
        "7": {"class_type": "WanImageToVideo", "inputs": {
            "positive": ["5", 0], "negative": ["6", 0], "vae": ["4", 0], "start_image": ["8", 0],
            "width": r["largeur"], "height": r["hauteur"], "length": r["images"], "batch_size": 1}},
        "8": {"class_type": "LoadImage", "inputs": {"image": image}},
        "9": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": r["decalage"]}},
        "10": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["2", 0], "shift": r["decalage"]}},
        # Premier expert : part du bruit total, s'arrête au relais en laissant le bruit restant au second.
        "11": {"class_type": "KSamplerAdvanced", "inputs": dict(echantillonneur, **{
            "model": ["9", 0], "latent_image": ["7", 2], "add_noise": "enable", "noise_seed": graine,
            "start_at_step": 0, "end_at_step": r["relais"], "return_with_leftover_noise": "enable"})},
        # Second expert : reprend au relais sans rajouter de bruit, va jusqu'au bout.
        "12": {"class_type": "KSamplerAdvanced", "inputs": dict(echantillonneur, **{
            "model": ["10", 0], "latent_image": ["11", 0], "add_noise": "disable", "noise_seed": 0,
            "start_at_step": r["relais"], "end_at_step": 10000, "return_with_leftover_noise": "disable"})},
        "13": {"class_type": "VAEDecode", "inputs": {"samples": ["12", 0], "vae": ["4", 0]}},
        "14": {"class_type": "CreateVideo", "inputs": {"images": ["13", 0], "fps": r["fps"]}},
        "15": {"class_type": "SaveVideo", "inputs": {"video": ["14", 0], "filename_prefix": prefixe,
                                                      "format": "mp4", "format.codec": "h264"}},
    }


def verifier_graphe(noeuds):
    """Compare classes et entrées du graphe à ce que publie le serveur (/object_info), sans rien soumettre."""
    try:
        infos = appel("/object_info", delai=120)
    except (urllib.error.URLError, OSError) as erreur:
        print("serveur injoignable (%s) : graphe non vérifié" % erreur)
        return False
    correct = True
    for cle, noeud in noeuds.items():
        classe = noeud["class_type"]
        if classe not in infos:
            print("nœud %s : classe %s absente du serveur%s" % (cle, classe, (
                " (ComfyUI lancé avant l'installation de ComfyUI-GGUF : le relancer)" if "GGUF" in classe else "")))
            correct = False
            continue
        attendu = infos[classe]["input"]
        connues = set(attendu.get("required", {})) | set(attendu.get("optional", {}))
        for entree in noeud["inputs"]:
            if entree.split(".")[0] not in connues:
                print("nœud %s (%s) : entrée inconnue %s" % (cle, classe, entree))
                correct = False
        for entree in attendu.get("required", {}):
            if entree not in noeud["inputs"]:
                print("nœud %s (%s) : entrée obligatoire absente %s" % (cle, classe, entree))
                correct = False
    print("graphe conforme au serveur" if correct else "graphe NON conforme")
    return correct


def faire_clip(image, prompt, negatif, graine, r, cible):
    """Calcule un clip et l'écrit dans cible. Rend la durée de calcul en secondes."""
    prefixe = "video/" + uuid.uuid4().hex[:8]
    debut = time.time()
    reponse = appel("/prompt", {"prompt": graphe(envoyer_image(image), prompt, negatif, graine, r, prefixe),
                                "client_id": uuid.uuid4().hex})
    if reponse.get("node_errors"):
        raise RuntimeError("graphe refusé : " + json.dumps(reponse["node_errors"], ensure_ascii=False)[:2000])
    identifiant = reponse["prompt_id"]
    while True:
        time.sleep(5)
        historique = appel("/history/" + identifiant)
        if identifiant in historique:
            break
    etat = historique[identifiant].get("status", {})
    if etat.get("status_str") != "success":
        raise RuntimeError("échec : " + json.dumps(etat, ensure_ascii=False)[:3000])
    produits = glob.glob(os.path.join(SORTIES_COMFY, prefixe + "*.mp4"))
    if not produits:
        raise RuntimeError("aucune vidéo dans la sortie : " + json.dumps(historique[identifiant].get("outputs", {}))[:800])
    os.makedirs(os.path.dirname(os.path.abspath(cible)), exist_ok=True)
    os.replace(produits[0], cible)  # même disque : déplacement, ComfyUI/output ne garde rien
    return time.time() - debut


def lire_file(chemin):
    """Rend la liste des clips (nom, image, prompt, négatif, graine, réglages) d'un fichier de file."""
    base = os.path.dirname(os.path.abspath(chemin))
    with open(chemin, encoding="utf-8") as fichier:
        donnees = json.load(fichier)
    communs = dict(REGLAGES, **donnees.get("reglages", {}))
    negatif_commun = donnees.get("negatif", NEGATIF_WAN)
    clips = []
    for plan in donnees["plans"]:
        r = dict(communs, **{k: v for k, v in plan.items() if k in REGLAGES})
        for graine in plan.get("graines", [1]):
            clips.append({"nom": "%s_g%d" % (plan["nom"], graine), "image": os.path.normpath(os.path.join(base, plan["image"])),
                          "prompt": plan["prompt"], "negatif": plan.get("negatif", negatif_commun),
                          "graine": graine, "r": r})
    return clips


def controler(r):
    if r["images"] % 4 != 1:
        sys.exit("--images doit valoir 4n + 1 (81, 49, 33…) : %d" % r["images"])
    if r["largeur"] % 16 or r["hauteur"] % 16:
        sys.exit("largeur et hauteur doivent être des multiples de 16")
    if not 0 < r["relais"] < r["pas"]:
        sys.exit("le relais doit tomber entre 0 et le nombre de pas")


def journal(dossier, ligne):
    print(ligne)
    with open(os.path.join(dossier, "journal.txt"), "a", encoding="utf-8") as fichier:
        fichier.write(time.strftime("%d/%m/%Y %H:%M:%S ") + ligne + "\n")


def main():
    lecteur = argparse.ArgumentParser()
    lecteur.add_argument("image", nargs="?")
    lecteur.add_argument("sortie", nargs="?")
    lecteur.add_argument("--prompt")
    lecteur.add_argument("--negatif", default=NEGATIF_WAN)
    lecteur.add_argument("--graine", type=int, default=1)
    lecteur.add_argument("--variantes", type=int, default=1)
    lecteur.add_argument("--file", help="fichier JSON de plans à dérouler")
    lecteur.add_argument("--dossier", help="dossier des vidéos de la file (par défaut : à côté du fichier, sorties/)")
    for nom, valeur in REGLAGES.items():
        lecteur.add_argument("--" + nom, type=type(valeur))
    lecteur.add_argument("--voir", action="store_true", help="afficher et vérifier le graphe sans rien calculer")
    options = lecteur.parse_args()
    imposes = {nom: getattr(options, nom) for nom in REGLAGES if getattr(options, nom) is not None}

    if options.file:
        clips = lire_file(options.file)
        for clip in clips:
            clip["r"].update(imposes)
        dossier = options.dossier or os.path.join(os.path.dirname(os.path.abspath(options.file)), "sorties")
    else:
        if not (options.image and options.sortie and options.prompt):
            lecteur.error("donner <image> <sortie.mp4> --prompt, ou --file")
        r = dict(REGLAGES, **imposes)
        racine, extension = os.path.splitext(options.sortie)
        clips = [{"nom": os.path.basename(racine) if options.variantes == 1 else "%s_%02d" % (os.path.basename(racine), i + 1),
                  "image": options.image, "prompt": options.prompt, "negatif": options.negatif,
                  "graine": options.graine + i, "r": r} for i in range(options.variantes)]
        dossier = os.path.dirname(os.path.abspath(options.sortie))
    for clip in clips:
        controler(clip["r"])

    if options.voir:
        premier = clips[0]
        noeuds = graphe("video/<image>", premier["prompt"], premier["negatif"], premier["graine"], premier["r"], "video/<prefixe>")
        print(json.dumps(noeuds, ensure_ascii=False, indent=1))
        print("%d clip(s) dans la file ; images manquantes : %s" % (len(clips), sorted({c["image"] for c in clips if not os.path.isfile(c["image"])}) or "aucune"))
        return 0 if verifier_graphe(noeuds) else 1

    try:
        appel("/system_stats")
    except (urllib.error.URLError, OSError):
        sys.exit("ComfyUI ne répond pas sur %s : lancer Lancer-serveur.bat" % SERVEUR)
    if "UnetLoaderGGUF" not in appel("/object_info/UnetLoaderGGUF"):
        sys.exit("le nœud ComfyUI-GGUF n'est pas chargé : relancer ComfyUI")

    os.makedirs(dossier, exist_ok=True)
    faits = ratés = 0
    journal(dossier, "début : %d clip(s)" % len(clips))
    for numero, clip in enumerate(clips, 1):
        cible = os.path.join(dossier, clip["nom"] + ".mp4")
        if os.path.isfile(cible):
            continue
        if not os.path.isfile(clip["image"]):
            journal(dossier, "%s : image de départ absente (%s), sauté" % (clip["nom"], clip["image"]))
            ratés += 1
            continue
        try:
            duree = faire_clip(clip["image"], clip["prompt"], clip["negatif"], clip["graine"], clip["r"], cible)
            faits += 1
            journal(dossier, "%s (%d/%d) : fait en %.1f min (%dx%d, %d images, %d pas)" % (
                clip["nom"], numero, len(clips), duree / 60, clip["r"]["largeur"], clip["r"]["hauteur"],
                clip["r"]["images"], clip["r"]["pas"]))
        except (urllib.error.URLError, ConnectionError) as erreur:
            journal(dossier, "%s : serveur perdu (%s), file arrêtée" % (clip["nom"], erreur))
            return 1
        except RuntimeError as erreur:
            ratés += 1
            journal(dossier, "%s : %s" % (clip["nom"], erreur))
    journal(dossier, "fin : %d fait(s), %d raté(s)" % (faits, ratés))
    try:
        appel("/free", {"unload_models": True, "free_memory": True})
    except (urllib.error.URLError, OSError):
        pass
    return 0 if not ratés else 1


if __name__ == "__main__":
    sys.exit(main())
