#!/usr/bin/env bash
# Télécharge ComfyUI portable et les modèles de génération 3D (TRELLIS.2, Pixal3D) dans ce dossier.
# Relançable : curl reprend un téléchargement interrompu (-C -) et saute un fichier complet.
# Les modèles sont rangés sous modeles/ avec l'arborescence attendue par ComfyUI/models/.
set -u
cd "$(dirname "$0")"

COMFY_VERSION="v0.47.0"
HF="https://huggingface.co"

get() {   # get <url> <fichier de destination>
    mkdir -p "$(dirname "$2")"
    echo "[$(date +%H:%M:%S)] $2"
    curl -L --fail --retry 5 --retry-delay 5 -C - -sS -o "$2" "$1" || echo "ECHEC $2"
}

# Archive d installation : une fois extraite, elle se range sur E:/Archives/generation-3d (09/12/2026).
get "https://github.com/Comfy-Org/ComfyUI/releases/download/$COMFY_VERSION/ComfyUI_windows_portable_nvidia.7z" \
    "ComfyUI_windows_portable_nvidia.7z"

for f in diffusion_models/pixal3d_int8_convrot.safetensors \
         clip_vision/dino_v3_L_naf_fp32.safetensors \
         vae/trellis_2_shape_vae_bf16.safetensors \
         vae/trellis_2_texture_vae_bf16.safetensors; do
    get "$HF/Comfy-Org/Pixal3D/resolve/main/$f" "modeles/$f"
done
# TRELLIS.2 (microsoft/TRELLIS.2-4B, MIT) : seul fichier propre ; le reste du flux est commun avec Pixal3D.
get "$HF/Comfy-Org/TRELLIS.2/resolve/main/diffusion_models/trellis_2_int8_convrot.safetensors" \
    "modeles/diffusion_models/trellis_2_int8_convrot.safetensors"
get "$HF/Comfy-Org/MoGe/resolve/main/geometry_estimation/moge_2_vitl_normal_fp16.safetensors" \
    "modeles/geometry_estimation/moge_2_vitl_normal_fp16.safetensors"
get "$HF/Comfy-Org/BiRefNet/resolve/main/background_removal/birefnet.safetensors" \
    "modeles/background_removal/birefnet.safetensors"

# Noeud maison (conditionnement TRELLIS.2 rectangulaire, essai) : se copie dans l'installation.
[ -d ComfyUI_windows_portable/ComfyUI/custom_nodes ] && cp noeuds/*.py ComfyUI_windows_portable/ComfyUI/custom_nodes/

echo "[$(date +%H:%M:%S)] TERMINE"
ls -la ComfyUI_windows_portable_nvidia.7z modeles/*/*.safetensors

# Bruitages : Stable Audio 3 Small SFX et son encodeur de texte (generer_son.py).
get "$HF/Comfy-Org/stable-audio-3/resolve/main/checkpoints/stable_audio_3_small_sfx.safetensors" \
    "modeles/checkpoints/stable_audio_3_small_sfx.safetensors"
get "$HF/Comfy-Org/stable-audio-3/resolve/main/text_encoders/t5gemma_b_b_ul2.safetensors" \
    "modeles/text_encoders/t5gemma_b_b_ul2.safetensors"
