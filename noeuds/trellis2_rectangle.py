"""
Nœud ComfyUI expérimental : conditionnement TRELLIS.2 à partir d'une image rectangulaire.

Le nœud natif Trellis2Conditioning ramène l'image à un carré (512 puis 1024 pixels) avant DINOv3.
Un objet long et fin n'y occupe qu'une bande : peu de carreaux de 16 × 16 pixels le décrivent.
DINOv3 place ses carreaux par des coordonnées normalisées (RoPE), il accepte donc un rectangle ; ce
nœud encode l'image recadrée (ImageCropToMask en largeur ≠ hauteur) à sa taille rectangulaire, avec
le même nombre de carreaux que le carré natif à chaque étape : largeur × hauteur = 1024² à l'étape
fine, 512² à l'étape grossière. TRELLIS.2 n'a été entraîné que sur des carrés : c'est un essai.

À copier dans ComfyUI/custom_nodes/ (telecharger.sh le fait).
"""
import math

import torch

import comfy.model_management
import comfy.utils


def _encoder(clip_vision_model, image_bchw, largeur, hauteur):
    """DINOv3 sur l'image redimensionnée en largeur × hauteur (multiples de 16) : séquence de descripteurs."""
    appareil = comfy.model_management.get_torch_device()
    img = comfy.utils.common_upscale(image_bchw, largeur, hauteur, "lanczos", "disabled").to(appareil)
    moyenne = torch.tensor(clip_vision_model.image_mean or [0.485, 0.456, 0.406], device=appareil).view(1, 3, 1, 1)
    ecart = torch.tensor(clip_vision_model.image_std or [0.229, 0.224, 0.225], device=appareil).view(1, 3, 1, 1)
    return clip_vision_model.model((img - moyenne) / ecart, skip_norm_elementwise=True)[0]


def _dimensions(rapport, cote_carre):
    """Rectangle de rapport largeur/hauteur donné, de même surface qu'un carré de côté cote_carre, en multiples de 16."""
    hauteur = cote_carre / math.sqrt(rapport)
    hauteur = max(16, int(round(hauteur / 16)) * 16)
    largeur = max(16, int(round(cote_carre * cote_carre / hauteur / 16)) * 16)
    return largeur, hauteur


class Trellis2ConditioningRect:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "clip_vision_model": ("CLIP_VISION",),
            "image": ("IMAGE", {"tooltip": "Image recadrée par ImageCropToMask, au rapport voulu (ex. 2048 × 512)."}),
        }}

    RETURN_TYPES = ("CONDITIONING", "CONDITIONING")
    RETURN_NAMES = ("positive", "negative")
    FUNCTION = "executer"
    CATEGORY = "model/conditioning/trellis"

    def executer(self, clip_vision_model, image):
        image = image[..., :3]
        rapport = image.shape[2] / image.shape[1]
        comfy.model_management.load_model_gpu(clip_vision_model.patcher)
        sortie = comfy.model_management.intermediate_device()
        grossiers, fins = [], []
        for b in range(image.shape[0]):
            element = image[b].movedim(-1, -3).unsqueeze(0).contiguous().float().clamp(0, 1)
            grossiers.append(_encoder(clip_vision_model, element, *_dimensions(rapport, 512)).to(sortie))
            fins.append(_encoder(clip_vision_model, element, *_dimensions(rapport, 1024)).to(sortie))
        grossier, fin = torch.cat(grossiers, dim=0), torch.cat(fins, dim=0)
        positif = [[grossier, {"embeds": fin}]]
        negatif = [[torch.zeros_like(grossier), {"embeds": torch.zeros_like(fin)}]]
        return (positif, negatif)


NODE_CLASS_MAPPINGS = {"Trellis2ConditioningRect": Trellis2ConditioningRect}
NODE_DISPLAY_NAME_MAPPINGS = {"Trellis2ConditioningRect": "Trellis2 Conditioning (rectangle)"}
