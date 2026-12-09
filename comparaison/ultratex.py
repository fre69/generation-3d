"""
Retexture un maillage existant par UltraTex (texturage multivue) à partir d'une image de référence.

    <python de ComfyUI> -I ultratex.py <maillage.glb> <image.png> <sortie.glb> [--lacet 0] [--roulis 0] [--distance 1.6]
                        [--rendu 1024] [--texture 4096] [--graine 1] [--sonde]

ComfyUI doit tourner (generators.ps1 start 3d). Modèles : dépôt Comfy-Org/UltraTex (FLUX.2 Klein 9B en
int8, LoRA UltraTex couleur et métal/rugosité, LoRA de distillation, VAE UltraTex, prompt vide), licence
FLUX Non-Commercial : à inscrire dans ASSETS.md si un objet texturé ainsi entre dans Grisou.

Le flux est le gabarit officiel 3d_ultratex_texture_3d_model.json, converti par generer_maillage.convertir.
Deux retouches :
- son sous-graphe « Control Settings » (deux constantes) est remplacé par ses valeurs (--rendu, --texture) ;
- la caméra de face venait de la vue 3D de l'interface (Load3DAdvanced, cadrée à la souris) : elle est
  remplacée par un CreateCameraInfo cadré sur le maillage (--lacet en degrés autour de l'axe vertical,
  --roulis pour la redresser si le fichier a la tête en bas, --distance en diamètres de la sphère
  englobante). L'image de référence est plaquée sur cette vue de
  face : elle doit montrer l'objet sous le même angle.

--inclinaison monte toute l'orbite (face comprise) de ce nombre de degrés.

--sonde ne dessine que les six vues de normales (sans charger FLUX), pour choisir --lacet : la première
vue est la vue de face.
"""
import argparse
import glob
import json
import os
import shutil
import sys
import time
import urllib.error
import uuid

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
from generer_maillage import COMFY, appel, convertir, elaguer, envoyer_image  # noqa: E402

GABARIT = "3d_ultratex_texture_3d_model.json"
SOUS_GRAPHE_REGLAGES = "233"            # « Control Settings » : sortie 0 = rendu, sortie 1 = texture


def gabarit():
    motif = os.path.join(COMFY, "python_embeded", "Lib", "site-packages", "comfyui_workflow_templates*",
                         "templates", GABARIT)
    with open(glob.glob(motif)[0], encoding="utf-8") as fichier:
        return json.load(fichier)


def un(graphe, genre):
    trouves = [i for i, n in graphe.items() if n["class_type"] == genre]
    assert len(trouves) == 1, (genre, trouves)
    return trouves[0]


def attendre(identifiant):
    while True:
        time.sleep(3)
        historique = appel("/history/" + identifiant)
        if identifiant in historique:
            etat = historique[identifiant].get("status", {})
            if etat.get("status_str") != "success":
                sys.exit("échec : " + json.dumps(etat, ensure_ascii=False)[:3000])
            return historique[identifiant]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("maillage")
    p.add_argument("image")
    p.add_argument("sortie")
    p.add_argument("--lacet", type=float, default=0.0)
    p.add_argument("--roulis", type=float, default=0.0)
    p.add_argument("--distance", type=float, default=1.6)
    p.add_argument("--rendu", type=int, default=1024)
    p.add_argument("--texture", type=int, default=4096)
    p.add_argument("--graine", type=int, default=1)
    p.add_argument("--inclinaison", type=float, default=0.0)
    p.add_argument("--sonde", action="store_true")
    o = p.parse_args()

    flux = gabarit()
    # Le sous-graphe n'est pas un nœud du serveur : on le retire avant conversion, puis on remplace
    # chacune de ses sorties par la valeur qu'elle portait.
    flux["nodes"] = [n for n in flux["nodes"] if str(n["id"]) != SOUS_GRAPHE_REGLAGES]
    graphe = convertir(flux, appel("/object_info"))
    valeurs = {0: o.rendu, 1: o.texture}
    for noeud in graphe.values():
        for nom, v in list(noeud["inputs"].items()):
            if isinstance(v, list) and len(v) == 2 and v[0] == SOUS_GRAPHE_REGLAGES:
                noeud["inputs"][nom] = valeurs[v[1]]

    # Maillage : copié dans input/3d, où Load3DAdvanced le cherche.
    dossier = os.path.join(COMFY, "ComfyUI", "input", "3d")
    os.makedirs(dossier, exist_ok=True)
    nom = "grisou_" + os.path.basename(o.maillage)
    shutil.copyfile(o.maillage, os.path.join(dossier, nom))
    charge = un(graphe, "Load3DAdvanced")
    graphe[charge]["inputs"].update({"model_file": "3d/" + nom, "viewport_state": {}})

    # Caméra de face cadrée sur le maillage, à la place de celle de la vue 3D de l'interface. --inclinaison la monte
    # (degrés) : toute l'orbite suit, les vues de dessus et de dessous restent celles du gabarit ; la vue de face
    # ne regarde alors plus l'objet sous l'angle de l'image de référence.
    composantes = un(graphe, "Get3DComponents")
    graphe["900"] = {"class_type": "CreateCameraInfo", "inputs": {
        "mode": "orbit", "mode.yaw": o.lacet, "mode.pitch": o.inclinaison, "mode.distance": o.distance,
        "target_x": 0.0, "target_y": 0.0, "target_z": 0.0, "roll": o.roulis, "fov": 35.0, "zoom": 1.0,
        "camera_type": "perspective", "mesh": [composantes, 0]}}
    orbite = un(graphe, "CreateCameraOrbit")
    graphe[orbite]["inputs"]["camera_info"] = ["900", 0]

    prefixe = "ultratex/" + uuid.uuid4().hex[:8]
    if o.sonde:
        rendu = un(graphe, "RenderMesh")
        graphe["901"] = {"class_type": "SaveImage", "inputs": {"images": [rendu, 0], "filename_prefix": prefixe + "_normales"}}
        graphe = elaguer(graphe, ["901"])
    else:
        sorties = [un(graphe, "SaveGLB")] + [i for i, n in graphe.items() if n["class_type"] == "SaveImageAdvanced"]
        graphe[sorties[0]]["inputs"]["filename_prefix"] = prefixe
        for i in sorties[1:]:
            canal = graphe[i]["inputs"]["filename_prefix"].rsplit("_", 1)[-1]
            graphe[i]["inputs"]["filename_prefix"] = prefixe + "_" + canal
        for n in graphe.values():
            if n["class_type"] == "KSampler":
                n["inputs"]["seed"] = o.graine if n["inputs"]["steps"] == 4 else o.graine + 3
        graphe[un(graphe, "LoadImage")]["inputs"]["image"] = envoyer_image(o.image)
        graphe = elaguer(graphe, sorties)

    debut = time.time()
    try:
        reponse = appel("/prompt", {"prompt": graphe, "client_id": uuid.uuid4().hex})
    except urllib.error.HTTPError as erreur:
        sys.exit("graphe refusé : " + erreur.read().decode("utf-8", "replace")[:3000])
    if reponse.get("node_errors"):
        sys.exit("graphe refusé : " + json.dumps(reponse["node_errors"], ensure_ascii=False)[:3000])
    attendre(reponse["prompt_id"])
    sortie_comfy = os.path.join(COMFY, "ComfyUI", "output", prefixe.replace("/", os.sep))
    produits = sorted(glob.glob(sortie_comfy + "*"), key=os.path.getmtime)
    os.makedirs(os.path.dirname(os.path.abspath(o.sortie)), exist_ok=True)
    base = os.path.splitext(o.sortie)[0]
    for chemin in produits:
        if chemin.endswith(".glb"):
            shutil.copyfile(chemin, o.sortie)
        else:
            shutil.copyfile(chemin, base + os.path.basename(chemin)[len(os.path.basename(prefixe)):])
    print("fait en %.0f s : %s" % (time.time() - debut, ", ".join(os.path.basename(c) for c in produits)))


if __name__ == "__main__":
    main()
