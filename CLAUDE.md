# Générateur de maillages 3D et de bruitages

Fabrique un objet 3D texturé (fichier GLB) à partir d'une image, en local, sur la carte graphique
du poste. Sert aux projets de jeu (Grisou) pour ce qui n'existe pas en pack gratuit. Les images
de départ viennent du générateur d'images voisin (`C:\PROJETS\generation-images`).

## Ce qui est installé

- **ComfyUI portable** (`ComfyUI_windows_portable/`, hors dépôt) : son propre Python et son propre
  PyTorch, indépendants de tout le reste du poste. Rien n'est installé dans le système.
- **Pixal3D** (famille TRELLIS.2), pris en charge nativement par ComfyUI : aucun nœud tiers.
  Modèles dans `ComfyUI/models/` (`diffusion_models`, `clip_vision`, `vae`, `geometry_estimation`,
  `background_removal`).
- **Stable Audio 3 Small SFX** pour les bruitages (`checkpoints`, `text_encoders`), lui aussi natif.
- `telecharger.sh` refait toute l'installation (archive de ComfyUI et modèles) sur un poste vierge.

Règle de sécurité, la même que pour le générateur d'images : **uniquement des modèles
`.safetensors` ou GGUF**, jamais de `.ckpt` / `.pt` / `.bin` (format pickle, peut contenir du code).
Le serveur n'écoute que sur `127.0.0.1`.

## Usage

1. Fermer ce qui occupe la carte graphique : **l'éditeur Unreal et le générateur d'images**
   (`koboldcpp`). Les deux générateurs ne tiennent pas ensemble en mémoire vidéo : si ComfyUI
   vient de travailler, le générateur d'images échoue (« KCPP SD generate failed ») tant que
   ComfyUI n'a pas rendu la sienne (`POST /free` avec `{"unload_models": true, "free_memory": true}`,
   ou arrêt du serveur).
2. `Lancer-serveur.bat`, attendre que `http://127.0.0.1:8188` réponde.
3. `python generer_maillage.py <image> <sortie.glb> [--faces 100000] [--texture 2048] [--graine 42]`
   (n'importe quel Python : bibliothèque standard seulement). `--voir` affiche le graphe envoyé
   sans le soumettre.
4. Arrêter le serveur.

L'image de départ : **un seul objet, centré, entier, sur fond blanc uni, vu de trois quarts,
éclairage doux sans ombre**. Le fond est retiré automatiquement. Ce que le modèle ne voit pas
(le dos) est inventé : une vue de trois quarts lui en montre le plus possible.

## Bruitages

`python generer_son.py "<description en anglais>" <sortie.wav> [--duree 4] [--variantes 6] [--graine 1] [--stereo]`

Un son sort en une seconde environ : en tirer plusieurs variantes d'un coup, et juger à l'oreille.
Le script ramène le son en mono (un moteur de jeu ne place dans l'espace qu'un son mono ; `--stereo`
pour une musique), coupe le silence aux deux bouts et amène la crête au même niveau. La durée
obtenue est plus courte que la durée demandée. ComfyUI n'écrit pas de WAV : il sort du FLAC,
converti par son propre Python (PyAV). Décrire **un seul événement**, sa matière et sa proximité
(« one single footstep on dry gravel, close microphone, dry, no reverb »).

## Comment marche `generer_maillage.py`

ComfyUI livre son flux Pixal3D au format de son interface graphique ; son API en attend un
autre. Le script convertit l'un en l'autre à partir de la description des nœuds que publie le
serveur (`/object_info`), remplace les aiguillages par la branche choisie (sinon l'API exigerait
aussi le modèle TRELLIS.2, non installé), ne garde que ce qui mène au fichier de sortie, puis
soumet et attend. Une mise à jour de ComfyUI qui change le flux se voit avec `--voir`.

## Limites

- L'objet sort **penché et tourné comme sur la photo de départ** : c'est à l'import dans le jeu de
  le redresser (pour Grisou : `Tools/prepare_models.py`).
- Le générateur d'images voisin tombe après quelques images d'affilée dans sa configuration rapide :
  un lot se fait en boucle, en le relançant (pour Grisou : `Tools/library.py images` ne refait que
  ce qui manque).

- Des **objets isolés**, pas des décors : ni paroi, ni salle, ni terrain.
- L'objet sort à une échelle et dans une orientation quelconques (environ un mètre, centré) :
  c'est à l'import dans le jeu de lui donner sa taille et son sens.
- Les structures fines ou ajourées (grillage, câbles) sortent pleines ou approximatives.
- Pas de squelette ni d'animation.
- Licence des modèles : à relever avant tout usage commercial ; chaque projet tient son registre
  (pour Grisou : `ASSETS.md`).
