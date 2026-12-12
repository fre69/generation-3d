"""
Fabrique un son (fichier WAV) à partir d'une description, avec Stable Audio 3 Medium dans ComfyUI.

Depuis le 12/12/2026, il ne sert plus qu'aux mélodies d'alerte de Grisou (musique, --stereo) : les bruitages
se font par MOSS-SoundEffect, dans C:/PROJETS/generation-sons. Le Medium (1,4 milliard de paramètres, musique et
bruitages) a remplacé le Small SFX (0,46 milliard), retiré à la demande du développeur.

    python generer_son.py "<description en anglais>" <sortie.wav> [--duree 4] [--graine 1] [--variantes 1] [--stereo]

Le serveur ComfyUI doit tourner (Lancer-serveur.bat) sur 127.0.0.1:8188. Bibliothèque standard seulement.

Avec --variantes N, le script écrit sortie_01.wav … sortie_NN.wav (graines successives) : un bruitage
se juge à l'oreille, autant en tirer plusieurs d'un coup. Le son est ramené en mono, sauf --stereo :
un moteur de jeu ne peut placer dans l'espace qu'un son mono. Le silence de début et de fin est coupé.

Le graphe est écrit ici à la main (sept nœuds), d'après le flux « Stable Audio 3 Medium » livré avec
ComfyUI (même encodeur de texte t5gemma) : huit pas, sans guidage, échantillonneur lcm. Le gabarit officiel
réécrit en plus la description par un petit modèle de langage (Qwen) : pas ici, nos descriptions sont déjà écrites.
"""
import argparse
import array
import glob
import json
import os
import subprocess
import sys
import time
import urllib.request
import uuid
import wave

SERVEUR = "http://127.0.0.1:8188"
ICI = os.path.dirname(os.path.abspath(__file__))
SORTIES = os.path.join(ICI, "ComfyUI_windows_portable", "ComfyUI", "output")
MODELE = "stable_audio_3_medium.safetensors"
ENCODEUR = "t5gemma_b_b_ul2.safetensors"


def appel(chemin, donnees=None, delai=120):
    requete = urllib.request.Request(SERVEUR + chemin)
    if donnees is not None:
        requete.data = json.dumps(donnees).encode("utf-8")
        requete.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(requete, timeout=delai) as reponse:
        return json.loads(reponse.read().decode("utf-8"))


def graphe(description, duree, graine, prefixe):
    noeuds = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": MODELE}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": ENCODEUR, "type": "stable_audio", "device": "default"}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": description, "clip": ["2", 0]}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["2", 0]}},
        "5": {"class_type": "EmptyLatentAudio", "inputs": {"seconds": duree, "batch_size": 1}},
        "6": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["3", 0], "negative": ["4", 0], "latent_image": ["5", 0],
            "seed": graine, "steps": 8, "cfg": 1.0, "sampler_name": "lcm", "scheduler": "simple", "denoise": 1.0}},
        "7": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
        "8": {"class_type": "SaveAudioAdvanced", "inputs": {"audio": ["7", 0], "filename_prefix": prefixe, "format": "flac"}},
    }
    return noeuds


# ComfyUI n'enregistre pas en WAV : il sort du FLAC, que la bibliothèque standard ne sait pas lire.
# La conversion est confiée au Python embarqué de ComfyUI, qui a PyAV.
PYTHON_COMFY = os.path.join(ICI, "ComfyUI_windows_portable", "python_embeded", "python.exe")
CONVERSION = """
import sys, wave, av
entree = av.open(sys.argv[1])
flux = entree.streams.audio[0]
remise = av.AudioResampler(format="s16", layout=flux.layout.name, rate=flux.rate)
with wave.open(sys.argv[2], "wb") as sortie:
    sortie.setnchannels(flux.channels); sortie.setsampwidth(2); sortie.setframerate(flux.rate)
    for trame in entree.decode(flux):
        for bloc in remise.resample(trame):
            sortie.writeframes(bloc.to_ndarray().tobytes())
"""


def en_wav(source):
    cible = os.path.splitext(source)[0] + ".wav"
    subprocess.run([PYTHON_COMFY, "-c", CONVERSION, source, cible], check=True)
    return cible


def nettoyer(source, cible, stereo, seuil=0.004):
    """Ramène en mono 16 bits, coupe le silence aux deux bouts, adoucit les extrémités pour éviter les clics."""
    with wave.open(source, "rb") as fichier:
        canaux, largeur, cadence = fichier.getnchannels(), fichier.getsampwidth(), fichier.getframerate()
        brut = fichier.readframes(fichier.getnframes())
    if largeur != 2:
        sys.exit("WAV en %d octets par échantillon, 2 attendus : %s" % (largeur, source))
    echantillons = array.array("h", brut)
    if not stereo and canaux > 1:
        echantillons = array.array("h", (sum(echantillons[i:i + canaux]) // canaux for i in range(0, len(echantillons), canaux)))
        canaux = 1
    limite = int(seuil * 32767)
    trames = len(echantillons) // canaux
    fort = [i for i in range(trames) if max(abs(echantillons[i * canaux + c]) for c in range(canaux)) > limite]
    if fort:
        marge = int(0.02 * cadence)
        debut, fin = max(0, fort[0] - marge), min(trames, fort[-1] + marge)
        echantillons = echantillons[debut * canaux:fin * canaux]
        trames = fin - debut
    # Niveau : le modèle sort des sons faibles et inégaux ; on amène la crête au même niveau pour tous.
    crete = max((abs(valeur) for valeur in echantillons), default=0)
    if crete > 0:
        gain = 0.85 * 32767 / crete
        echantillons = array.array("h", (int(valeur * gain) for valeur in echantillons))
    fondu = min(int(0.01 * cadence), trames // 2)
    for i in range(fondu):
        for c in range(canaux):
            echantillons[i * canaux + c] = echantillons[i * canaux + c] * i // fondu
            echantillons[(trames - 1 - i) * canaux + c] = echantillons[(trames - 1 - i) * canaux + c] * i // fondu
    with wave.open(cible, "wb") as fichier:
        fichier.setnchannels(canaux)
        fichier.setsampwidth(2)
        fichier.setframerate(cadence)
        fichier.writeframes(echantillons.tobytes())
    return trames / cadence


def main():
    lecteur = argparse.ArgumentParser()
    lecteur.add_argument("description")
    lecteur.add_argument("sortie")
    lecteur.add_argument("--duree", type=float, default=4.0, help="durée demandée au modèle, en secondes")
    lecteur.add_argument("--graine", type=int, default=1)
    lecteur.add_argument("--variantes", type=int, default=1)
    lecteur.add_argument("--stereo", action="store_true", help="garder les deux canaux (ambiances non localisées)")
    options = lecteur.parse_args()

    racine, extension = os.path.splitext(options.sortie)
    os.makedirs(os.path.dirname(os.path.abspath(options.sortie)), exist_ok=True)
    for numero in range(options.variantes):
        prefixe = "sons/" + uuid.uuid4().hex[:8]
        debut = time.time()
        reponse = appel("/prompt", {"prompt": graphe(options.description, options.duree, options.graine + numero, prefixe),
                                    "client_id": uuid.uuid4().hex})
        if reponse.get("node_errors"):
            sys.exit("graphe refusé : " + json.dumps(reponse["node_errors"], ensure_ascii=False)[:2000])
        identifiant = reponse["prompt_id"]
        while True:
            time.sleep(1)
            historique = appel("/history/" + identifiant)
            if identifiant in historique:
                break
        etat = historique[identifiant].get("status", {})
        if etat.get("status_str") != "success":
            sys.exit("échec : " + json.dumps(etat, ensure_ascii=False)[:3000])
        produits = glob.glob(os.path.join(SORTIES, prefixe + "*.flac"))
        if not produits:
            sys.exit("aucun fichier audio dans la sortie : " + json.dumps(historique[identifiant].get("outputs", {}))[:800])
        cible = options.sortie if options.variantes == 1 else "%s_%02d%s" % (racine, numero + 1, extension or ".wav")
        duree = nettoyer(en_wav(produits[0]), cible, options.stereo)
        print("%s : %.1f s de son, fait en %.0f s" % (cible, duree, time.time() - debut))
    return 0


if __name__ == "__main__":
    sys.exit(main())
