"""
Lance generer_maillage.py pour chaque combinaison (objet, modèle, réglage) en relevant le temps
et la mémoire vidéo occupée (nvidia-smi, toutes les 0,5 s). Résultats ajoutés à mesures.json.

    python mesurer.py <modele> [<modele>...]      (pixal3d, trellis2)
"""
import json
import os
import subprocess
import sys
import threading
import time

ICI = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(ICI, "..", "generer_maillage.py")
IMAGES = {"fusil": r"C:\PROJETS\Grisou\Tools\models\fusil_chasse.png",
          "pal": r"C:\PROJETS\Grisou\Tools\models\pal.png"}
REGLAGES = {"80k_2048": ("80000", "2048"), "200k_2048": ("200000", "2048"), "200k_4096": ("200000", "4096")}
MESURES = os.path.join(ICI, "mesures.json")


def memoire():
    sortie = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                            capture_output=True, text=True).stdout
    return int(sortie.strip().splitlines()[0])


def un_essai(modele, objet, reglage):
    faces, texture = REGLAGES[reglage]
    sortie = os.path.join(ICI, "%s_%s_%s.glb" % (objet, modele, reglage))
    pic, fini = [memoire()], threading.Event()
    depart = pic[0]

    def surveiller():
        while not fini.is_set():
            pic[0] = max(pic[0], memoire())
            time.sleep(0.5)

    fil = threading.Thread(target=surveiller)
    fil.start()
    debut = time.time()
    resultat = subprocess.run([sys.executable, SCRIPT, IMAGES[objet], sortie, "--modele", modele,
                               "--faces", faces, "--texture", texture], capture_output=True, text=True, errors="replace")
    duree = time.time() - debut
    fini.set()
    fil.join()
    ligne = {"objet": objet, "modele": modele, "reglage": reglage, "secondes": round(duree),
             "vram_depart_mio": depart, "vram_pic_mio": pic[0], "ok": resultat.returncode == 0,
             "taille_mo": round(os.path.getsize(sortie) / 1e6, 1) if os.path.exists(sortie) else None,
             "journal": (resultat.stdout + resultat.stderr)[-600:]}
    print(json.dumps(ligne, ensure_ascii=False), flush=True)
    toutes = json.load(open(MESURES, encoding="utf-8")) if os.path.exists(MESURES) else []
    toutes.append(ligne)
    json.dump(toutes, open(MESURES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


for modele in sys.argv[1:]:
    for objet in IMAGES:
        for reglage in REGLAGES:
            un_essai(modele, objet, reglage)
