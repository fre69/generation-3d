"""
Fabrique un maillage 3D texturé (GLB) à partir d'une image, avec Pixal3D ou TRELLIS.2 dans ComfyUI.

    python generer_maillage.py <image> <sortie.glb> [--modele trellis2] [--faces 200000] [--texture 2048] [--graine 42]

Le serveur ComfyUI doit tourner (Lancer-serveur.bat) sur 127.0.0.1:8188. Ce script n'a besoin
que de la bibliothèque standard de Python : il peut être lancé par n'importe quel Python.

Fonctionnement : ComfyUI livre un flux de travail Pixal3D au format de son interface graphique.
Son API attend un autre format (un dictionnaire de nœuds avec leurs entrées nommées). Ce script
convertit le premier en le second à l'aide de la description des nœuds que publie le serveur
(/object_info), ne garde que ce qui mène au fichier de sortie, puis soumet le tout.
"""
import argparse
import glob
import json
import os
import shutil
import sys
import time
import urllib.parse
import urllib.request
import uuid

SERVEUR = "http://127.0.0.1:8188"
ICI = os.path.dirname(os.path.abspath(__file__))
COMFY = os.path.join(ICI, "ComfyUI_windows_portable")
GABARIT = "3d_pixal3d_trellis2_image_to_model.json"

# Entrées qui se règlent par un champ de l'interface (et non par un lien) : leurs valeurs sont
# rangées, dans l'ordre, dans « widgets_values » du flux de travail.
TYPES_A_CHAMP = {"INT", "FLOAT", "STRING", "BOOLEAN", "COMBO", "COLOR", "LOAD_3D"}
# Nœuds de commentaire. Les nœuds d'aperçu, eux, sont gardés : dans ce flux ils transmettent
# l'image qu'ils affichent, et d'autres nœuds en dépendent. L'élagage retire ceux qui ne servent pas.
NOEUDS_IGNORES = {"Note", "MarkdownNote"}


def appel(chemin, donnees=None, delai=120):
    requete = urllib.request.Request(SERVEUR + chemin)
    if donnees is not None:
        requete.data = json.dumps(donnees).encode("utf-8")
        requete.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(requete, timeout=delai) as reponse:
        return json.loads(reponse.read().decode("utf-8"))


def envoyer_image(chemin):
    """Dépose l'image dans le dossier d'entrée de ComfyUI (requête multipart, sans bibliothèque)."""
    frontiere = uuid.uuid4().hex
    nom = "grisou_" + os.path.basename(chemin)
    with open(chemin, "rb") as fichier:
        contenu = fichier.read()
    corps = (("--%s\r\nContent-Disposition: form-data; name=\"image\"; filename=\"%s\"\r\n"
              "Content-Type: application/octet-stream\r\n\r\n" % (frontiere, nom)).encode("utf-8")
             + contenu
             + ("\r\n--%s\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n--%s--\r\n"
                % (frontiere, frontiere)).encode("utf-8"))
    requete = urllib.request.Request(SERVEUR + "/upload/image", data=corps)
    requete.add_header("Content-Type", "multipart/form-data; boundary=" + frontiere)
    with urllib.request.urlopen(requete, timeout=120) as reponse:
        return json.loads(reponse.read().decode("utf-8"))["name"]


def trouver_gabarit():
    motif = os.path.join(COMFY, "python_embeded", "Lib", "site-packages", "comfyui_workflow_templates*", "templates", GABARIT)
    trouves = glob.glob(motif)
    if not trouves:
        sys.exit("flux de travail introuvable : " + motif)
    with open(trouves[0], encoding="utf-8") as fichier:
        return json.load(fichier)


def convertir(flux, infos):
    """Flux de travail de l'interface -> graphe pour l'API. Renvoie {id: {class_type, inputs}}."""
    liens = {lien[0]: (str(lien[1]), lien[2]) for lien in flux["links"]}   # id -> (nœud source, sortie)
    graphe = {}
    for noeud in flux["nodes"]:
        genre = noeud["type"]
        if genre in NOEUDS_IGNORES or noeud.get("mode") in (2, 4):          # ignoré, muet ou court-circuité
            continue
        if genre not in infos:
            sys.exit("nœud inconnu du serveur : " + genre)
        entrees = {}
        valeurs = list(noeud.get("widgets_values") or [])
        relies = {e["name"]: e["link"] for e in noeud.get("inputs", []) if e.get("link") is not None}
        definition = infos[genre]["input"]
        for groupe in ("required", "optional"):
            for nom, spec in definition.get(groupe, {}).items():
                nature = spec[0]
                options = spec[1] if len(spec) > 1 and isinstance(spec[1], dict) else {}
                if nature == "COMFY_DYNAMICCOMBO_V3":
                    # Liste dont chaque choix apporte ses propres réglages : la valeur choisie, puis
                    # les réglages de ce choix, que l'API attend sous le nom « liste.réglage ».
                    if valeurs:
                        cle = valeurs.pop(0)
                        entrees[nom] = cle
                        for option in options.get("options", []):
                            if option.get("key") != cle:
                                continue
                            for sous_groupe in ("required", "optional"):
                                for sous_nom in option.get("inputs", {}).get(sous_groupe, {}):
                                    if valeurs:
                                        entrees["%s.%s" % (nom, sous_nom)] = valeurs.pop(0)
                    continue
                a_champ = isinstance(nature, list) or nature in TYPES_A_CHAMP
                if a_champ and not options.get("forceInput"):
                    if valeurs:
                        entrees[nom] = valeurs.pop(0)
                        # Une graine est suivie, dans l'interface, d'un champ « fixe / aléatoire ».
                        if options.get("control_after_generate") and valeurs:
                            valeurs.pop(0)
                if nom in relies:
                    source, sortie = liens[relies[nom]]
                    entrees[nom] = [source, sortie]
        graphe[str(noeud["id"])] = {"class_type": genre, "inputs": entrees}
    return graphe


def resoudre_aiguillages(graphe):
    """
    Remplace chaque aiguillage (ComfySwitchNode) par la branche choisie. Sans cela, l'API
    validerait aussi la branche inutilisée, donc exigerait les deux modèles (Pixal3D et TRELLIS.2)
    et les chargerait tous deux.
    """
    def booleen(valeur):
        if isinstance(valeur, list):                       # relié à un nœud « booléen »
            return bool(graphe[valeur[0]]["inputs"].get("value"))
        return bool(valeur)

    choix = {}
    for identifiant, noeud in graphe.items():
        if noeud["class_type"] == "ComfySwitchNode":
            branche = "on_true" if booleen(noeud["inputs"].get("switch")) else "on_false"
            choix[identifiant] = noeud["inputs"].get(branche)

    def suivre(reference):
        while isinstance(reference, list) and reference[0] in choix:
            reference = choix[reference[0]]
        return reference

    for noeud in graphe.values():
        for nom, valeur in list(noeud["inputs"].items()):
            if isinstance(valeur, list) and len(valeur) == 2 and isinstance(valeur[0], str):
                noeud["inputs"][nom] = suivre(valeur)
    for identifiant in choix:
        del graphe[identifiant]


def elaguer(graphe, sorties):
    """Ne garde que les nœuds dont dépendent les sorties voulues."""
    utiles, pile = set(), list(sorties)
    while pile:
        identifiant = pile.pop()
        if identifiant in utiles or identifiant not in graphe:
            continue
        utiles.add(identifiant)
        for valeur in graphe[identifiant]["inputs"].values():
            if isinstance(valeur, list) and len(valeur) == 2 and isinstance(valeur[0], str):
                pile.append(valeur[0])
    return {identifiant: noeud for identifiant, noeud in graphe.items() if identifiant in utiles}


def un_seul(graphe, genre):
    trouves = [identifiant for identifiant, noeud in graphe.items() if noeud["class_type"] == genre]
    if len(trouves) != 1:
        sys.exit("attendu un seul nœud %s, trouvé %d" % (genre, len(trouves)))
    return trouves[0]


def main():
    lecteur = argparse.ArgumentParser()
    lecteur.add_argument("image")
    lecteur.add_argument("sortie")
    lecteur.add_argument("--faces", type=int, default=200000, help="nombre de triangles après simplification")
    lecteur.add_argument("--texture", type=int, default=2048, help="taille des textures, en pixels")
    lecteur.add_argument("--graine", type=int, default=42)
    lecteur.add_argument("--modele", choices=("trellis2", "pixal3d"), default="trellis2",
                         help="modèle de diffusion : les deux partagent tout le reste du flux")
    lecteur.add_argument("--voir", action="store_true", help="afficher le graphe envoyé, sans le soumettre")
    options = lecteur.parse_args()

    infos = appel("/object_info")
    graphe = convertir(trouver_gabarit(), infos)
    # Le gabarit aiguille trois entrées (modèle, conditionnement positif et négatif) sur un même
    # booléen « Switch to Trellis2 » : le fixer avant de résoudre les aiguillages.
    graphe[un_seul(graphe, "PrimitiveBoolean")]["inputs"]["value"] = options.modele == "trellis2"
    resoudre_aiguillages(graphe)
    sortie = un_seul({i: n for i, n in graphe.items() if n["class_type"] == "Save3DAdvanced"}, "Save3DAdvanced")
    graphe = elaguer(graphe, [sortie])

    prefixe = "grisou/" + uuid.uuid4().hex[:8]
    graphe[sortie]["inputs"]["filename_prefix"] = prefixe
    graphe[un_seul(graphe, "DecimateMesh")]["inputs"]["target_face_count"] = options.faces
    for noeud in graphe.values():
        if noeud["class_type"] == "PrimitiveInt":
            noeud["inputs"]["value"] = options.texture          # « Texture Resolution » du gabarit
        if noeud["class_type"] == "KSampler":
            noeud["inputs"]["seed"] = options.graine

    if options.voir:
        for identifiant, noeud in sorted(graphe.items(), key=lambda paire: int(paire[0])):
            print(identifiant, noeud["class_type"], json.dumps(noeud["inputs"], ensure_ascii=False))
        return 0

    graphe[un_seul(graphe, "LoadImage")]["inputs"]["image"] = envoyer_image(options.image)
    debut = time.time()
    reponse = appel("/prompt", {"prompt": graphe, "client_id": uuid.uuid4().hex})
    if reponse.get("node_errors"):
        sys.exit("graphe refusé : " + json.dumps(reponse["node_errors"], ensure_ascii=False)[:2000])
    identifiant = reponse["prompt_id"]
    print("soumis :", identifiant)

    while True:
        time.sleep(5)
        historique = appel("/history/" + identifiant)
        if identifiant in historique:
            break
    resultat = historique[identifiant]
    etat = resultat.get("status", {})
    if etat.get("status_str") != "success":
        sys.exit("échec : " + json.dumps(etat, ensure_ascii=False)[:3000])

    produits = sorted(glob.glob(os.path.join(COMFY, "ComfyUI", "output", prefixe + "*")), key=os.path.getmtime)
    modeles = [chemin for chemin in produits if chemin.lower().endswith((".glb", ".gltf", ".obj", ".fbx"))]
    if not modeles:
        sys.exit("aucun maillage dans la sortie : " + json.dumps(resultat.get("outputs", {}), ensure_ascii=False)[:1500])
    os.makedirs(os.path.dirname(os.path.abspath(options.sortie)), exist_ok=True)
    shutil.copyfile(modeles[-1], options.sortie)
    print("maillage écrit en %.0f s : %s (%.1f Mo)" % (time.time() - debut, options.sortie, os.path.getsize(options.sortie) / 1e6))
    return 0


if __name__ == "__main__":
    sys.exit(main())
