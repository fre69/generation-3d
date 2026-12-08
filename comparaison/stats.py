"""Relève, pour chaque GLB du dossier, le nombre de triangles et la taille des textures -> stats.json."""
import glob
import json
import os
import struct

ICI = os.path.dirname(os.path.abspath(__file__))


def taille_image(octets):
    if octets[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", octets[16:24])
    i = 2                                                   # JPEG : chercher un marqueur SOFn
    while i < len(octets):
        marqueur, longueur = octets[i + 1], struct.unpack(">H", octets[i + 2:i + 4])[0]
        if 0xC0 <= marqueur <= 0xCF and marqueur not in (0xC4, 0xC8, 0xCC):
            h, w = struct.unpack(">HH", octets[i + 5:i + 9])
            return w, h
        i += 2 + longueur
    return None


resultats = {}
for chemin in sorted(glob.glob(os.path.join(ICI, "*.glb"))):
    donnees = open(chemin, "rb").read()
    longueur_json = struct.unpack("<I", donnees[12:16])[0]
    gltf = json.loads(donnees[20:20 + longueur_json])
    binaire = donnees[20 + longueur_json + 8:]
    triangles = 0
    for maillage in gltf["meshes"]:
        for primitive in maillage["primitives"]:
            acces = gltf["accessors"][primitive["indices"]] if "indices" in primitive else gltf["accessors"][primitive["attributes"]["POSITION"]]
            triangles += acces["count"] // 3
    tailles = set()
    for image in gltf.get("images", []):
        vue = gltf["bufferViews"][image["bufferView"]]
        debut = vue.get("byteOffset", 0)
        t = taille_image(binaire[debut:debut + vue["byteLength"]])
        if t:
            tailles.add("%d" % t[0] if t[0] == t[1] else "%dx%d" % t)
    resultats[os.path.basename(chemin)] = {"triangles": triangles, "textures": "/".join(sorted(tailles, key=lambda x: int(x.split("x")[0])))}
json.dump(resultats, open(os.path.join(ICI, "stats.json"), "w"), indent=1)
for nom, s in resultats.items():
    print(nom, s)
