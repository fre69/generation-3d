"""
Essai de Hunyuan3D 2.1 (forme seule, sans texture) sur les images de Grisou, pour comparer à TRELLIS.2.

    <python de ComfyUI> -I hunyuan21.py <objet|image.png> <sortie.glb> [--graine 42] [--pas 30]
                        [--cfg 5] [--octree 256] [--seuil 0.6] [--marge 0.15]

ComfyUI doit tourner (generators.ps1 start 3d). Le modèle attendu est
models/checkpoints/hunyuan_3d_v2.1.safetensors : le checkpoint officiel de Tencent
(hunyuan3d-dit-v2-1/model.fp16.ckpt) remis à plat (préfixes model. / vae. / conditioner.).

Licence : Tencent Hunyuan Community, qui ne s'applique pas dans l'Union européenne. Usage d'essai
seulement ; rien de ce qui sort d'ici n'entre dans Grisou sans décision du développeur.

Le flux est celui du gabarit officiel de ComfyUI (3d_hunyuan3d-v2.1.json), écrit directement au
format de l'API, précédé du détourage du flux TRELLIS.2 (BiRefNet) : l'objet est posé au centre d'un
carré blanc pur avec une marge de 15 % de chaque côté, comme le fait le prétraitement de Tencent
(border_ratio 0.15). CLIPVisionEncode ne fait ensuite qu'un recadrage central, sans rien couper.

Le détourage est indispensable : les images de Grisou ont un fond blanc cassé avec une ombre douce.
Un premier essai, recadré sans détourer, laissait un rectangle à peine visible autour de l'objet, et
Hunyuan3D l'a modelé : le fusil est sorti en bas-relief sur une plaque.
"""
import argparse
import glob
import json
import os
import shutil
import sys
import time
import uuid

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
from generer_maillage import COMFY, appel, envoyer_image  # noqa: E402

IMAGES = {"fusil": r"C:\PROJETS\Grisou\Tools\models\fusil_chasse.png",
          "pal": r"C:\PROJETS\Grisou\Tools\models\pal.png"}


def graphe(image, prefixe, o):
    return {
        "1": {"class_type": "ImageOnlyCheckpointLoader", "inputs": {"ckpt_name": "hunyuan_3d_v2.1.safetensors"}},
        "2": {"class_type": "LoadImage", "inputs": {"image": image}},
        "20": {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "birefnet.safetensors"}},
        "21": {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["20", 0], "image": ["2", 0]}},
        # pad_factor : la boîte de l'objet multipliée par 1 / (1 - 2 × marge), soit 1,43 pour 15 %.
        "22": {"class_type": "ImageCropToMask", "inputs": {
            "images": ["2", 0], "masks": ["21", 0], "width": 1024, "height": 1024,
            "pad_factor": round(1 / (1 - 2 * o.marge), 3), "grow_mask": 0, "background": "#FFFFFF"}},
        "23": {"class_type": "SaveImage", "inputs": {"images": ["22", 0], "filename_prefix": prefixe + "_entree"}},
        "3": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 1.0}},
        "13": {"class_type": "CLIPVisionEncode", "inputs": {"clip_vision": ["1", 1], "image": ["22", 0], "crop": "center"}},
        "6": {"class_type": "Hunyuan3Dv2Conditioning", "inputs": {"clip_vision_output": ["13", 0]}},
        "4": {"class_type": "EmptyLatentHunyuan3Dv2", "inputs": {"resolution": 4096, "batch_size": 1}},
        "7": {"class_type": "KSampler", "inputs": {
            "model": ["3", 0], "positive": ["6", 0], "negative": ["6", 1], "latent_image": ["4", 0],
            "seed": o.graine, "steps": o.pas, "cfg": o.cfg, "sampler_name": "euler", "scheduler": "normal",
            "denoise": 1.0}},
        "8": {"class_type": "VAEDecodeHunyuan3D", "inputs": {
            "samples": ["7", 0], "vae": ["1", 2], "num_chunks": 8000, "octree_resolution": o.octree}},
        "9": {"class_type": "VoxelToMesh", "inputs": {"voxel": ["8", 0], "algorithm": "surface net", "threshold": o.seuil}},
        "10": {"class_type": "SaveGLB", "inputs": {"mesh": ["9", 0], "filename_prefix": prefixe}},
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("image")
    p.add_argument("sortie")
    p.add_argument("--graine", type=int, default=42)
    p.add_argument("--pas", type=int, default=30)
    p.add_argument("--cfg", type=float, default=5.0)
    p.add_argument("--octree", type=int, default=256)
    p.add_argument("--seuil", type=float, default=0.6)
    p.add_argument("--marge", type=float, default=0.15)
    o = p.parse_args()

    source = IMAGES.get(o.image, o.image)
    prefixe = "3d/h21_" + uuid.uuid4().hex[:8]
    flux = graphe(envoyer_image(source), prefixe, o)
    debut = time.time()
    reponse = appel("/prompt", {"prompt": flux, "client_id": uuid.uuid4().hex})
    if reponse.get("node_errors"):
        sys.exit("graphe refusé : " + json.dumps(reponse["node_errors"], ensure_ascii=False)[:2000])
    identifiant = reponse["prompt_id"]
    while True:
        time.sleep(3)
        historique = appel("/history/" + identifiant)
        if identifiant in historique:
            break
    etat = historique[identifiant].get("status", {})
    if etat.get("status_str") != "success":
        sys.exit("échec : " + json.dumps(etat, ensure_ascii=False)[:3000])
    produits = sorted(glob.glob(os.path.join(COMFY, "ComfyUI", "output", prefixe.replace("/", os.sep) + "*.glb")),
                      key=os.path.getmtime)
    if not produits:
        sys.exit("aucun maillage en sortie")
    os.makedirs(os.path.dirname(os.path.abspath(o.sortie)), exist_ok=True)
    shutil.copyfile(produits[-1], o.sortie)
    print("maillage écrit en %.0f s : %s (%.1f Mo)" % (time.time() - debut, o.sortie, os.path.getsize(o.sortie) / 1e6))


if __name__ == "__main__":
    main()
