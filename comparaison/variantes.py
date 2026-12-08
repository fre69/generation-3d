"""
Essaie des réglages internes du flux que generer_maillage.py ne règle pas (pas de diffusion,
remaillage), sur TRELLIS.2 en 80000 / 2048. Réutilise les fonctions du script ; résultats
ajoutés à mesures.json sous le nom de réglage de la variante.

    python variantes.py [variante ...] [--objets fusil pal] [--graines 42 7 ...]

Sans variante : toutes. Avec --graines, chaque maillage est nommé <objet>_trellis2_<variante>_g<graine>.glb.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, ".."))
import generer_maillage as g  # noqa: E402

IMAGES = {"fusil": r"C:\PROJETS\Grisou\Tools\models\fusil_chasse.png",
          "pal": r"C:\PROJETS\Grisou\Tools\models\pal.png",
          # La même photo tournée de 38° : le fusil couvre plus de pixels du carré vu par le modèle.
          "fusil_diag": os.path.join(ICI, "sources", "fusil_diag.png")}


def pas_x2(graphe):
    for n in graphe.values():
        if n["class_type"] == "KSampler":
            n["inputs"]["steps"] *= 2


def remaillage_fin(graphe):
    n = graphe[g.un_seul(graphe, "RemeshMesh")]["inputs"]
    n["resolution"], n["smooth_iters"] = 1024, 5


def les_deux(graphe):
    pas_x2(graphe)
    remaillage_fin(graphe)


def poids_bf16(graphe):
    graphe[g.un_seul(graphe, "UNETLoader")]["inputs"]["unet_name"] = "trellis_2_bf16.safetensors"


def aucune(graphe):
    """Le flux tel quel (TRELLIS.2 int8) : sert de témoin quand on compare des graines."""


def marge_1(graphe):
    """Marge du recadrage à 1,0 : la valeur que l'infobulle de Trellis2Conditioning donne pour TRELLIS.2."""
    graphe[g.un_seul(graphe, "ImageCropToMask")]["inputs"]["pad_factor"] = 1.0


def bande(largeur, hauteur):
    """Recadrage rectangulaire et conditionnement par noeuds/trellis2_rectangle.py (à copier dans custom_nodes)."""
    def retouche(graphe):
        recadrage = graphe[g.un_seul(graphe, "ImageCropToMask")]["inputs"]
        recadrage["width"], recadrage["height"] = largeur, hauteur
        graphe[g.un_seul(graphe, "Trellis2Conditioning")]["class_type"] = "Trellis2ConditioningRect"
    return retouche


VARIANTES = {"int8": aucune, "carre_noeud": bande(1024, 1024), "bande2": bande(1456, 728), "bande4": bande(2048, 512), "marge1": marge_1, "pas_x2": pas_x2, "remesh_fin": remaillage_fin, "pas_x2_remesh_fin": les_deux, "bf16": poids_bf16}


def memoire():
    sortie = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                            capture_output=True, text=True).stdout
    return int(sortie.strip().splitlines()[0])


def generer(objet, nom, retouche, graine=42):
    graphe = g.convertir(g.trouver_gabarit(), g.appel("/object_info"))
    graphe[g.un_seul(graphe, "PrimitiveBoolean")]["inputs"]["value"] = True
    g.resoudre_aiguillages(graphe)
    sortie = g.un_seul({i: n for i, n in graphe.items() if n["class_type"] == "Save3DAdvanced"}, "Save3DAdvanced")
    graphe = g.elaguer(graphe, [sortie])
    prefixe = "grisou/" + uuid.uuid4().hex[:8]
    graphe[sortie]["inputs"]["filename_prefix"] = prefixe
    graphe[g.un_seul(graphe, "DecimateMesh")]["inputs"]["target_face_count"] = 80000
    for n in graphe.values():
        if n["class_type"] == "PrimitiveInt":
            n["inputs"]["value"] = 2048
        if n["class_type"] == "KSampler":
            n["inputs"]["seed"] = graine
    retouche(graphe)
    graphe[g.un_seul(graphe, "LoadImage")]["inputs"]["image"] = g.envoyer_image(IMAGES[objet])

    pic, fini = [memoire()], threading.Event()

    def surveiller():
        while not fini.is_set():
            pic[0] = max(pic[0], memoire())
            time.sleep(0.5)

    fil = threading.Thread(target=surveiller)
    fil.start()
    debut = time.time()
    identifiant = g.appel("/prompt", {"prompt": graphe, "client_id": uuid.uuid4().hex})["prompt_id"]
    while True:
        time.sleep(2)
        historique = g.appel("/history/" + identifiant)
        if identifiant in historique:
            break
    duree = time.time() - debut
    fini.set()
    fil.join()
    ok = historique[identifiant].get("status", {}).get("status_str") == "success"
    cible = os.path.join(ICI, "%s_trellis2_%s.glb" % (objet, nom))
    produits = sorted(p for p in os.listdir(os.path.join(g.COMFY, "ComfyUI", "output", "grisou"))
                      if p.startswith(prefixe.split("/")[1]) and p.endswith(".glb"))
    if ok and produits:
        shutil.copyfile(os.path.join(g.COMFY, "ComfyUI", "output", "grisou", produits[-1]), cible)
    ligne = {"objet": objet, "modele": "trellis2", "reglage": nom, "secondes": round(duree),
             "vram_pic_mio": pic[0], "ok": ok and bool(produits),
             "taille_mo": round(os.path.getsize(cible) / 1e6, 1) if os.path.exists(cible) else None}
    print(json.dumps(ligne), flush=True)
    chemin = os.path.join(ICI, "mesures.json")
    toutes = json.load(open(chemin, encoding="utf-8"))
    toutes.append(ligne)
    json.dump(toutes, open(chemin, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


lecteur = argparse.ArgumentParser()
lecteur.add_argument("variantes", nargs="*", choices=list(VARIANTES) + [[]], default=[])
lecteur.add_argument("--objets", nargs="+", choices=list(IMAGES), default=list(IMAGES))
lecteur.add_argument("--graines", nargs="+", type=int)
options = lecteur.parse_args()
# Les graines en boucle intérieure : un modèle reste chargé pour toute sa série.
for nom in options.variantes or VARIANTES:
    for objet in options.objets:
        for graine in options.graines or [42]:
            generer(objet, "%s_g%d" % (nom, graine) if options.graines else nom, VARIANTES[nom], graine)
