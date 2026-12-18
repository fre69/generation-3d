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

# Vidéo : Wan 2.2 I2V A14B (Wan-AI, Apache 2.0) en GGUF Q5_K_M, ses deux experts (debut puis fin du debruitage),
# l'encodeur de texte UMT5 et le VAE de Wan 2.1. Le GGUF se lit par le noeud tiers ComfyUI-GGUF (city96,
# Apache 2.0), fige au commit relu le 18/12/2026, plus le paquet Python gguf.
for f in HighNoise/Wan2.2-I2V-A14B-HighNoise-Q5_K_M.gguf LowNoise/Wan2.2-I2V-A14B-LowNoise-Q5_K_M.gguf; do
    get "$HF/QuantStack/Wan2.2-I2V-A14B-GGUF/resolve/main/$f" "modeles/unet/$(basename "$f")"
done
get "$HF/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors" \
    "modeles/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors"
get "$HF/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/vae/wan_2.1_vae.safetensors" \
    "modeles/vae/wan_2.1_vae.safetensors"
if [ -d ComfyUI_windows_portable/ComfyUI/custom_nodes ] && [ ! -d ComfyUI_windows_portable/ComfyUI/custom_nodes/ComfyUI-GGUF ]; then
    git clone -q https://github.com/city96/ComfyUI-GGUF.git ComfyUI_windows_portable/ComfyUI/custom_nodes/ComfyUI-GGUF &&
    git -C ComfyUI_windows_portable/ComfyUI/custom_nodes/ComfyUI-GGUF checkout -q 6ea2651 &&
    ComfyUI_windows_portable/python_embeded/python.exe -m pip install -q "gguf>=0.13.0"
fi

# Retouche d'image (retoucher_image.py) : encodeur de texte Qwen3 8B de FLUX.2 Klein. Le reste (modèle int8, VAE, LoRA de
# distillation) est celui d'UltraTex, repris des dépôts Comfy-Org cités dans CLAUDE.md.
get "$HF/Comfy-Org/flux2-klein-9B/resolve/main/split_files/text_encoders/qwen_3_8b_fp8mixed.safetensors" \
    "modeles/text_encoders/qwen_3_8b_fp8mixed.safetensors"

# Bruitages : Stable Audio 3 Small SFX et son encodeur de texte (generer_son.py).
get "$HF/Comfy-Org/stable-audio-3/resolve/main/checkpoints/stable_audio_3_small_sfx.safetensors" \
    "modeles/checkpoints/stable_audio_3_small_sfx.safetensors"
get "$HF/Comfy-Org/stable-audio-3/resolve/main/text_encoders/t5gemma_b_b_ul2.safetensors" \
    "modeles/text_encoders/t5gemma_b_b_ul2.safetensors"
