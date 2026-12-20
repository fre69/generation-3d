# Générateur de maillages 3D, de bruitages et de vidéos

Fabrique un objet 3D texturé (fichier GLB) à partir d'une image, en local, sur la carte graphique
du poste. Sert aux projets de jeu (Grisou) pour ce qui n'existe pas en pack gratuit. Les images
de départ viennent du générateur d'images voisin (`C:\PROJETS\generation-images`).

Dépôt public GitHub **`fre69/generation-3d`** : scripts, page de comparaison, doc. Ni ComfyUI ni les
modèles (`.gitignore`) : `telecharger.sh` les retélécharge ; les modèles d'UltraTex et de bruitage se
reprennent des dépôts Comfy-Org cités plus bas.

## Ce qui est installé

- **ComfyUI portable** (`ComfyUI_windows_portable/`, hors dépôt) : son propre Python et son propre
  PyTorch, indépendants de tout le reste du poste. Rien n'est installé dans le système.
- **TRELLIS.2** (Microsoft, `trellis_2_int8_convrot.safetensors`, licence MIT) et **Pixal3D**
  (Tencent ARC, licence MIT), tous deux pris en charge nativement par ComfyUI : aucun nœud tiers.
  Ce sont deux modèles de diffusion interchangeables dans le **même** flux ComfyUI : encodeur
  d'image (DINOv3), VAE TRELLIS.2, détourage (BiRefNet) et post-traitement sont communs ; Pixal3D
  y ajoute MoGe (estimation du champ de vision). Modèles dans `ComfyUI/models/` (`diffusion_models`,
  `clip_vision`, `vae`, `geometry_estimation`, `background_removal`). Les deux tiennent dans la
  carte de 16 Go grâce à la version int8 (environ 12 Go au pic ; les 24 Go annoncés par Microsoft
  valent pour le code d'origine en bf16).
- **Stable Audio 3 Medium** pour la musique courte (mélodies d'alerte de Grisou), `checkpoints/stable_audio_3_medium.safetensors` (9,2 Go) et `text_encoders/t5gemma_b_b_ul2.safetensors`, lui aussi natif. Il a remplacé le Small SFX le 12/12/2026 (Small supprimé) ; il fait aussi, pour commencer, les bruits continus de Grisou (moteurs, sifflements, courant d'air : `SOUND_MEDIUM` de `Tools/library.py`), les autres bruitages sont passés à MOSS-SoundEffect, dans `C:\PROJETS\generation-sons`.
- **Wan 2.2 I2V A14B** (Wan-AI, licence Apache 2.0) pour la vidéo, installé le 18/12/2026 : d'une image et d'un
  texte vers un clip de quelques secondes (pour Grisou : une fausse archive filmée de 1956, à partir de captures
  du jeu). Version GGUF Q5_K_M de QuantStack, deux fichiers de 10,8 Go dans `unet/` (`HighNoise` pose la
  composition et le mouvement, `LowNoise` affine ; un seul sur la carte à la fois), encodeur
  `text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors` et `vae/wan_2.1_vae.safetensors` (Comfy-Org). Choisi
  plutôt que les 14B du catalogue d'Unsloth Studio, qui n'y existent qu'en texte vers vidéo et en FP8 ou bf16
  (40 à 69 Go) : trop lourds pour 16 Go de carte et 32 Go de mémoire vive. Le GGUF se lit par le **nœud tiers**
  `custom_nodes/ComfyUI-GGUF` (city96, Apache 2.0, nœud « Unet Loader (GGUF) »), relu avant installation
  (aucun appel réseau, aucun lancement de programme) et figé au commit `6ea2651`, avec le paquet Python `gguf`.
  Lent : à faire tourner la nuit, ComfyUI seul sur la machine (éditeur Unreal et autres générateurs fermés).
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
3. `python generer_maillage.py <image> <sortie.glb> [--modele trellis2|pixal3d] [--faces 80000] [--texture 2048] [--graine 42]`
   (n'importe quel Python : bibliothèque standard seulement). `--voir` affiche le graphe envoyé
   sans le soumettre. `--modele` vaut `trellis2` par défaut (voir plus bas). Une génération
   complète prend moins d'une minute ; relancer la même image avec la même graine ne refait
   que le post-traitement (ComfyUI garde la diffusion en cache).
4. Arrêter le serveur.

L'image de départ : **un seul objet, centré, entier, sur fond blanc uni, vu de trois quarts,
éclairage doux sans ombre**. Le fond est retiré automatiquement. Ce que le modèle ne voit pas
(le dos) est inventé : une vue de trois quarts lui en montre le plus possible.

## TRELLIS.2 ou Pixal3D

Comparés le 08/12/2026 sur deux objets de Grisou (fusil de chasse, pal) avec la même image et la
même graine (`comparaison/` : `mesurer.py` génère et mesure, `serveur.py` sert `index.html`, qui
affiche les maillages côte à côte et en tire des captures) :

- **TRELLIS.2 donne une géométrie nettement plus propre** : arêtes franches, pièces distinctes
  (chien, pontet, sûreté du fusil), écorce et nœuds du pal en relief, galets détachés. Pixal3D
  sort des formes « fondues », boursouflées, avec des coulures de texture (taches roses en cire).
- **Pixal3D colle davantage aux couleurs de la photo** (veinage du bois plus contrasté) et garde la
  pose de l'image ; TRELLIS.2 invente plus librement les détails et pose l'objet dans son propre
  repère (le fusil sort retourné de 180°) : à redresser à l'import comme le reste.
- Temps et mémoire vidéo équivalents.

D'où **TRELLIS.2 par défaut** ; `--modele pixal3d` reste là pour un objet dont la couleur prime
sur la forme.

**`--faces` au-delà de 80 000 et `--texture 4096` n'apportent rien de visible** : la texture est
cuite à partir des couleurs portées par les voxels (`BakeTextureFromVoxel`), dont la finesse est
fixée par la résolution du modèle, pas par la taille de l'image ; la carte de normales reste à 2048
quel que soit `--texture`. Ils ne font que grossir le fichier (un 200k/4096 pèse trois fois un
80k/2048). La qualité se joue sur le modèle et sur l'image de départ.

Réglages internes du flux essayés sur TRELLIS.2 (`comparaison/variantes.py`) : doubler les pas de
diffusion donne un autre tirage, pas un meilleur (détails parfois perdus, temps +50 %) ; remailler
plus fin (`RemeshMesh` 1024 et 5 passes de lissage au lieu de 768 et 20) ne change presque rien.
Le gabarit est laissé tel quel. La résolution de l'étape de raffinement (`Trellis2UpsampleStage`,
1536) est déjà le maximum du modèle.

La version non quantifiée de TRELLIS.2 (`trellis_2_bf16.safetensors`, même source, 10,3 Go, hors
`telecharger.sh`) a aussi été essayée à la place de l'int8 : elle tient sur la carte (environ 14 Go
au pic) mais est un tiers plus lente, et donne un autre tirage plutôt qu'un objet plus fin (plus de
pièces sur la bascule du fusil, avec des trous ; couleurs du bois un peu plus proches de la photo ;
pontet moins net). Fichier supprimé après les essais ;
`comparaison/variantes.py bf16` demande de le retélécharger dans `diffusion_models`.
Sur six graines du fusil (`variantes.py int8 bf16 --objets fusil --graines ...`), aucune des deux
versions ne l'emporte : la graine pèse bien plus que la précision, et le bf16 a même plus de taches
de texture (aplats noirs sur la bascule).

## Ce qui limite vraiment le détail : le cadrage de l'image

Le modèle ne voit l'image qu'à travers DINOv3, ramenée à un carré de 1024 pixels et découpée en
carreaux de 16 × 16 (`_dinov3_encode`, `comfy_extras/nodes_trellis2.py`). C'est fixé par
l'entraînement : une autre taille donnerait au modèle des descripteurs qu'il n'a jamais vus. Un
objet long et fin posé à l'horizontale (fusil, outil) n'occupe qu'une bande de ce carré, soit une
dizaine de carreaux de haut : une gravure, une détente ou une vis y tient dans un ou deux carreaux,
et le modèle les invente. Leviers à essayer, du côté de l'image de départ :

- **Objet long en diagonale** dans l'image (`comparaison/sources/fusil_diag.png`, la photo tournée de
  38°) : sur trois graines, pièces plus fidèles à la photo (platine latérale, deux détentes) deux
  fois sur trois, mais l'objet peut sortir penché : à redresser à l'import.
- Une image par sous-ensemble (bascule seule, crosse seule) n'a de sens que pour un objet qu'on
  assemblerait ensuite : pas essayé.
- La marge du recadrage à 1,0 (valeur de l'infobulle de `Trellis2Conditioning`, le gabarit garde
  1,1) n'a rien amélioré et a donné un gros artefact sur une graine sur trois : laissée à 1,1.
- **Image rectangulaire** (`noeuds/trellis2_rectangle.py`, nœud maison copié dans `custom_nodes` :
  DINOv3 encode le recadrage en bande au lieu du carré, même nombre de carreaux) : **échec**. Le
  modèle croit toujours voir un carré et comprime l'objet en largeur dans le rapport de la bande :
  fusil trapu en 2:1, écrasé avec quatre canons en 4:1. Ce nœud passé en carré redonne exactement
  le résultat natif (contrôle). Variantes `bande2`, `bande4`, `carre_noeud` de `variantes.py`.

## Autres modèles d'image vers maillage

Un « white mesh » de la démo en ligne de Hunyuan3D (40 000 triangles sans texture ni normales,
écrit par trimesh), comparé au fusil TRELLIS.2 : silhouette plus fidèle à la photo (crosse, pontet
à deux détentes), mais surfaces molles et bosselées ; TRELLIS.2 a des pièces plus nettes, en partie
inventées. Et sa licence l'exclut de toute façon en Europe.

**Hunyuan3D 2.1 en local, essai du 09/12/2026** (forme seule) : `comparaison/hunyuan21.py`, flux du
gabarit `3d_hunyuan3d-v2.1.json` précédé du détourage BiRefNet ; page `comparaison/geometrie.html`
(`?fichiers=a.glb,b.glb`, même matériau gris pour tous, servie par `serveur.py`). Le modèle est
`models/checkpoints/hunyuan_3d_v2.1.safetensors`, tiré du checkpoint officiel de Tencent
(`hunyuan3d-dit-v2-1/model.fp16.ckpt`, un dictionnaire `model` / `vae` / `conditioner`) remis à plat
avec ces trois préfixes : c'est ce qu'attend `ImageOnlyCheckpointLoader`. Licence : aucune dans l'UE,
usage d'essai seulement ; le modèle a été retiré après l'essai (corbeille, 09/12/2026) : le refaire de la
même façon pour un nouvel essai. Constats sur le fusil et le pal (graine 42), une minute par objet :
- Même verdict que la démo en ligne : silhouette plus fidèle à l'image (crosse droite, pontet à deux
  détentes), surfaces lisses et molles ; TRELLIS.2 garde des arêtes nettes, la clé d'ouverture, le
  relief de l'écorce, quitte à inventer la forme de la crosse.
- `octree_resolution` 384 au lieu de 256 : un peu plus net, deux fois plus de faces, 60 % plus lent.
- **Détourer est indispensable.** Les images du générateur ont un fond blanc cassé et une ombre douce :
  recadrées sans détourage, le rectangle à peine visible autour de l'objet est sorti en plaque, le
  fusil en bas-relief dessus (`fusil_hunyuan21_plaque_g42.glb`).
- Les maillages de `SaveGLB` n'ont pas de normales et pas toutes leurs faces dans le même sens :
  `geometrie.html` les recalcule et dessine les deux faces.

## Retexturer un maillage : UltraTex (texturage multivue)

**Essai du 09/12/2026, nettement meilleur que la texture de TRELLIS.2 ; retenu dans la chaîne des objets
de Grisou** (skill `modele3d`, étape 5 bis) : le développeur trouve formes et finitions bien mieux respectées,
la couleur restant à améliorer. Gabarit natif de ComfyUI
`3d_ultratex_texture_3d_model.json` : le maillage est rendu en normales sous six angles, FLUX.2 Klein 9B
avec les LoRA UltraTex peint ces vues d'après l'image de référence, puis les vues sont reprojetées sur
les UV du maillage (couleur, puis métal et rugosité, en 4096). Modèles du dépôt `Comfy-Org/UltraTex`,
environ 12,7 Go dans `models/` (diffusion_models, loras, vae, embeddings). Licence **FLUX
Non-Commercial** : à inscrire dans `ASSETS.md` de Grisou si un objet texturé ainsi entre dans le jeu.

`comparaison/ultratex.py <maillage.glb> <image.png> <sortie.glb> [--lacet] [--distance] [--sonde]`
convertit le gabarit (son sous-graphe « Control Settings » remplacé par ses deux valeurs) et remplace
la caméra de face, cadrée à la souris dans l'interface, par un `CreateCameraInfo` cadré sur le maillage.
Une quarantaine de secondes par objet.

- **L'image de référence est plaquée sur la première vue** : le maillage doit s'y montrer comme sur
  la photo. `--sonde` ne dessine que les six vues de normales, sans charger FLUX, pour le vérifier.
  Le fusil (`Grisou/Tools/models/pret/fusil_chasse.glb`, orienté pour Unreal) demandait `--lacet 270`
  et d'être retourné de 180° autour de sa longueur (Z) : `RenderMesh` oriente la caméra par sa
  direction « haut » et **ignore le roulis** de `CreateCameraInfo`. Retourner le maillage (trimesh)
  garde ses UV.
- `--distance 2.0` (en diamètres de la sphère englobante, champ de 35°) laisse à l'objet long la même
  place que sur l'image ; à 1,6 le fusil sortait du cadre.
- Constats sur le fusil : veinage du bois, gravure et quadrillage lisibles, reflets du métal ; le flanc
  que la photo ne montre pas est inventé de façon cohérente. Défaut : la bande entre les canons, vue
  de dessus, sort bleu-noir. La texture de TRELLIS.2, à côté, est floue et sans détail.
- En main dans Grisou (vue à la première personne) : on voit surtout le dessus de l'arme, la face que
  l'orbite à hauteur (tangage 0) couvre le moins. Le bois y sort lisse, rouge et verni, la gravure des
  flancs ne se voit presque plus. Ce n'est pas un défaut de couverture : le gabarit a déjà une vue de
  dessus (UltraTex travaille sur six vues fixes : quatre autour, dessus, dessous, dans cet ordre).
- Orbite inclinée de 25° (`--inclinaison 25`, toute l'orbite monte, face comprise) : pas mieux. Le bois
  ne change guère, le métal sort bruni presque noir et la gravure argentée de la bascule disparaît. On
  reste à plat (`--inclinaison 0`, défaut). Les caméras d'orbite sont bornées à ±89°, et leur lacet ne
  tourne pas l'image vue de dessus : seuls les pôles de `CreateCameraOrbit` donnent la vue de dessus
  dans le sens attendu.

**Du texte au maillage** : TRELLIS.2 et Pixal3D ne prennent qu'une image. TRELLIS première version
avait des modèles texte (`microsoft/TRELLIS-text-*`, MIT), plus anciens et moins bons ; le « texte
vers 3D » de Hunyuan3D, Tripo, Meshy ou Rodin passe en interne par une image (et ce ne sont, dans
ComfyUI, que des API payantes). La chaîne texte → image (générateur voisin) → TRELLIS.2 fait la même
chose, en local, en laissant choisir la meilleure image avant de la mettre en volume.

- **Hunyuan3D 2.0 / 2.1** (Tencent, flux natifs dans ComfyUI) : sa licence *Tencent Hunyuan
  Community* **exclut l'Union européenne** : inutilisable ici hors essai (voir plus haut). Hunyuan3D 3.x et Rodin ne sont que
  des API payantes (gabarits `api_*`).
- **TripoSG** (VAST-AI, MIT) : forme seule, sans texture, et pas de prise en charge native dans
  ComfyUI (nœud tiers).
- **Stable Point Aware 3D** (Stability AI, licence communautaire) : plus ancien, en dessous de
  TRELLIS.2.
- **Pixal3D multivue** (`3d_pixal3d_multi_views`, modèle déjà installé) : plusieurs vues du même objet
  en entrée ; demande des vues cohérentes entre elles, que le générateur d'images ne garantit pas.

## Vidéo (Wan 2.2 I2V A14B)

`python generer_video.py <image> <sortie.mp4> --prompt "<description en anglais>" [--graine 1] [--variantes N]`
pour un clip, `python generer_video.py --file <plan.json> [--dossier <sorties>]` pour une file de nuit (format du
fichier dans l'en-tête du script). `--voir` affiche le graphe et le compare à ce que publie le serveur
(`/object_info`) sans rien soumettre ni charger : utilisable même quand la carte est prise.

- **ComfyUI seul sur la machine** : éditeur Unreal, générateur d'images et Unsloth Studio fermés. Les deux experts
  passent l'un après l'autre sur la carte, l'encodeur et l'expert en attente restent en mémoire vive.
- **Réglage complet de Wan** : 20 pas, guidage 3,5, décalage 8, relais à 10 pas, 16 images par seconde. Le gabarit
  officiel de ComfyUI passe par une LoRA d'accélération à 4 pas (lightx2v) : non installée, plus rapide mais moins
  fidèle ; à essayer si la nuit ne suffit pas.
- `--images` vaut 4n + 1 (81 = 5 s) ; largeur et hauteur multiples de 16. L'image de départ est recadrée au centre à
  ce format.
- **Une file se relance telle quelle** : un clip déjà fait est sauté, un raté est noté et la suite continue ; perte du
  serveur = file arrêtée. Durées de calcul et erreurs dans `journal.txt`, à côté des vidéos. ComfyUI/output ne garde
  rien : la vidéo est déplacée vers sa sortie.
- **Mesuré sur le premier clip** (19/12/2026, 640 × 480, 81 images, 20 pas, ComfyUI seul sur la carte) : **18 minutes**
  par clip, 52 s par pas, autant pour chaque expert. L'expert Q5 ne tient pas entier dans la carte (8,7 Go chargés,
  1,7 Go laissés en mémoire vive) ; ce débordement ne coûte presque rien, le temps part dans le calcul lui-même (le Q4
  ne ferait guère gagner). Mémoire vive : environ 9 Go libres sur 32 pendant chaque expert, mais **presque plus rien
  (moins de 300 Mo, 120 Mo au plus bas sur une file de 18 clips le 20/12/2026, sans raté, 17,6 à 18,1 min par clip) pendant deux à trois minutes au relais d'un expert à l'autre**, les deux étant alors en mémoire :
  rien d'autre de lourd ne doit tourner pendant une file (éditeur, compilation, navigateur chargé). Pour aller plus
  vite : des clips plus courts (49 images) ou la LoRA lightx2v à 4 pas, pas la quantification.

## Retouche d'image (FLUX.2 Klein 9B)

`python retoucher_image.py <image> <sortie.png> --consigne "<consigne en anglais>" [--graine 1] [--variantes N] [--rapide]`
(`--voir` comme pour la vidéo). Même modèle qu'UltraTex (`flux-2-klein-base-9b_int8_convrot`, VAE `ultratex_flux2_vae_fp32`),
graphe d'après le gabarit « image_flux2_klein_image_edit_9b_base » : l'image source (environ 1 mégapixel) est donnée en
référence, la consigne dit quoi changer et quoi garder. 20 pas et guidage 5 par défaut ; `--rapide` ajoute la LoRA de
distillation (4 pas, guidage 1). Usage pour Grisou : repeindre des mannequins posés dans une capture du jeu en gens
d'une époque, avant de l'animer par `generer_video.py`. **Demande l'encodeur de texte de Klein**
(`text_encoders/qwen_3_8b_fp8mixed.safetensors`, 8,7 Go, `Comfy-Org/flux2-klein-9B`, installé le 18/12/2026, dans
`telecharger.sh`) : UltraTex s'en passe (prompt vide précalculé dans `embeddings/`). Licence FLUX Non-Commercial. Une retouche prend environ 65 s (20 pas, 1 mégapixel).

## Sons (mélodies d'alerte ; les bruitages sont dans `C:\PROJETS\generation-sons`)

`python generer_son.py "<description en anglais>" <sortie.wav> [--duree 4] [--variantes 6] [--graine 1] [--stereo]`

Un son sort en une seconde environ : en tirer plusieurs variantes d'un coup, et juger à l'oreille.
Le script ramène le son en mono (un moteur de jeu ne place dans l'espace qu'un son mono ; `--stereo`
pour une musique), coupe le silence aux deux bouts et amène la crête au même niveau. La durée
obtenue est plus courte que la durée demandée. ComfyUI n'écrit pas de WAV : il sort du FLAC,
converti par son propre Python (PyAV). Décrire **un seul événement**, sa matière et sa proximité
(« one single footstep on dry gravel, close microphone, dry, no reverb »).

## Comment marche `generer_maillage.py`

ComfyUI livre son flux Pixal3D/TRELLIS.2 au format de son interface graphique ; son API en attend
un autre. Le script convertit l'un en l'autre à partir de la description des nœuds que publie le
serveur (`/object_info`), fixe le booléen « Switch to Trellis2 » du gabarit selon `--modele`,
remplace les aiguillages par la branche choisie (sinon l'API validerait et chargerait les deux
modèles), ne garde que ce qui mène au fichier de sortie, puis soumet et attend.
Une mise à jour de ComfyUI qui change le flux se voit avec `--voir`.

## Limites

- L'objet sort dans une orientation quelconque : **penché et tourné comme sur la photo** avec
  Pixal3D, **dans le repère propre du modèle** avec TRELLIS.2 (le fusil d'essai est sorti retourné
  de 180°). C'est à l'import dans le jeu de le redresser (pour Grisou : `Tools/prepare_models.py`).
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

## Sorties gardées

`ComfyUI/output` ne sert que de passage : chaque script ramasse ce qu'il vient d'y produire (préfixe propre) et le copie ailleurs. Il se vide après une copie vérifiée sur le NAS ; la dernière, faite le 12/12/2026 (4 Go : maillages, sorties d'UltraTex, sons), est dans `W:\SAVE\Projets\generation-3d\ComfyUI_output`, les essais de générateurs de `comparaison/` dans `W:\SAVE\Projets\generation-3d\comparaison`. Un modèle écrasé s'y retrouve (le casque de spéléo de Grisou a été restauré ainsi le 11/12/2026, depuis `output/ultratex/`).
