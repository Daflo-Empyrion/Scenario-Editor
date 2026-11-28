# -*- coding: utf-8 -*-
"""Cinematique « Protocole Phenix » v2 : rendu photorealiste.

Sources visuelles :
- Terre : photo REELLE Apollo 17 (tools/_phenix_assets/earth_apollo17.jpg,
  telechargee depuis Wikimedia Commons — domaine public NASA).
- Explosions nucleaires : sprites radiaux composites (coeur blanc ->
  couronne jaune-orange -> onde de choc), SIMULTANEES sur 5 points du
  globe, croissance realiste.
- Onde IEM : anneaux qui s'etendent DEPUIS le limbe terrestre VERS la
  camera (perspective elliptique), silhouette de la station Vigie-1 en
  contre-jour au premier plan.
- Terre fusion : la meme photo recoloree en incandescent (LUT orange/blanc
  sur la luminance) + glow atmospherique + failles brillantes.
- Audio : battement de coeur synthetise pendant la phase noire (sinon le
  joueur croit la video finie — demande Daflo 27/11).

Format : WebM VP8 + Vorbis renomme .mp4 (identique vanilla Gamestart_2,
lu par le WebView du jeu — voir fiche cerveau video-openhtmlwindow-webm-vp8).

Usage : python tools/_phenix_video.py [--scenario <chemin>]
"""
import argparse
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1156, 430, 30
DUREES = [(0, 8), (8, 18), (18, 28), (28, 35), (35, 40), (40, 52), (52, 60)]
ASSETS = Path(__file__).resolve().parent / "_phenix_assets"
FONT_CACHE = {}


def font(taille):
    if taille not in FONT_CACHE:
        FONT_CACHE[taille] = ImageFont.truetype("arial.ttf", taille)
    return FONT_CACHE[taille]


def texte(img, s, y, taille=30, alpha=255):
    d = ImageDraw.Draw(img, "RGBA")
    f = font(taille)
    w = d.textlength(s, font=f)
    d.text(((W - w) / 2, y), s, font=f, fill=(235, 242, 255, alpha))


def charger_terre():
    """Photo Apollo 17 : disque redimensionne pour le rendu (360 px)."""
    im = Image.open(ASSETS / "earth_apollo17.jpg").convert("RGB")
    a = np.array(im.convert("L"))
    masque = a > 25
    ys, xs = np.where(masque)
    cx, cy = (xs.min() + xs.max()) // 2, (ys.min() + ys.max()) // 2
    r = (xs.max() - xs.min()) // 2
    carre = im.crop((cx - r, cy - r, cx + r, cy + r)).resize((360, 360),
                                                             Image.LANCZOS)
    return np.array(carre)


def etoiles_fond(rng, n=500):
    x = rng.integers(0, W, n)
    y = rng.integers(0, H, n)
    b = rng.integers(40, 230, n).astype(np.uint8)
    img = np.zeros((H, W, 3), np.uint8)
    img[y, x] = np.stack([b, b, np.minimum(255, b + 25)], -1)
    return img


def poser_terre(fond, terre, cx, cy, diam, luminosite=1.0):
    """Compose le globe photo sur le fond + halo atmospherique."""
    r = diam // 2
    x0, x1 = max(0, cx - r), min(W, cx + r)
    y0, y1 = max(0, cy - r), min(H, cy + r)
    if x1 <= x0 or y1 <= y0:
        return fond
    petite = Image.fromarray(terre).resize((x1 - x0, y1 - y0), Image.LANCZOS)
    patch = np.array(petite).astype(np.float32)
    lw, lh = patch.shape[1], patch.shape[0]
    gx = np.linspace(1.25, 0.35, lw)[None, :, None]
    patch = np.clip(patch * luminosite * gx, 0, 255)
    zone = fond[y0:y1, x0:x1].astype(np.float32)
    disque_y, disque_x = np.mgrid[0:lh, 0:lw]
    d2 = ((disque_x - lw / 2) / (lw / 2)) ** 2 + \
         ((disque_y - lh / 2) / (lh / 2)) ** 2
    dans = d2 <= 1.0
    zone[dans] = patch[dans]
    fond[y0:y1, x0:x1] = zone.astype(np.uint8)
    # halo : couronne dessinee LOCALEMENT (un blur du fond complet diffuse
    # le patch Terre hors du disque = carre bleu visible, vecu 27/11)
    couronne = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    dc = ImageDraw.Draw(couronne)
    dc.ellipse([1, 1, lw - 2, lh - 2], outline=(70, 120, 210, 170),
               width=7)
    couronne = couronne.filter(ImageFilter.GaussianBlur(3))
    cour = np.array(couronne).astype(np.float32)
    zone2 = fond[y0:y1, x0:x1].astype(np.float32)
    bord = (d2 > 0.97)
    a = cour[:, :, 3:4] / 255.0 * bord[:, :, None]
    teinte = np.array([45, 90, 190], np.float32)
    zone2 = np.clip(zone2 * (1 - a) + teinte * a, 0, 255)
    fond[y0:y1, x0:x1] = zone2.astype(np.uint8)
    return fond


def sprite_explosion(r):
    """Coeur blanc, couronne jaune-orange, anneau de choc. Couche additive."""
    s = r * 2
    yy, xx = np.mgrid[0:s, 0:s]
    d = np.sqrt((xx - r) ** 2 + (yy - r) ** 2) / max(r, 1)
    coeur = np.exp(-(d / 0.22) ** 2)
    couronne = np.exp(-((d - 0.45) / 0.28) ** 2)
    choc = np.exp(-((d - 0.92) / 0.10) ** 2) * 0.7
    couche = np.zeros((s, s, 3), np.float32)
    couche[..., 0] = coeur * 255 + couronne * 200 + choc * 90
    couche[..., 1] = coeur * 235 + couronne * 150 + choc * 40
    couche[..., 2] = coeur * 200 + couronne * 40
    return np.clip(couche, 0, 255)


def composit_add(fond, sprite, cx, cy):
    h, w = sprite.shape[:2]
    x0, x1 = cx - w // 2, cx - w // 2 + w
    y0, y1 = cy - h // 2, cy - h // 2 + h
    sx0, sy0 = max(0, -x0), max(0, -y0)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(W, x1), min(H, y1)
    if x1 <= x0 or y1 <= y0:
        return
    spr = sprite[sy0:sy0 + (y1 - y0), sx0:sx0 + (x1 - x0)]
    zone = fond[y0:y1, x0:x1].astype(np.float32)
    zone[:] = np.clip(zone + spr, 0, 255)
    fond[y0:y1, x0:x1] = zone.astype(np.uint8)


def station_vigie(img, cx, cy, echelle=1.0, lumieres=True):
    """Silhouette de Vigie-1 en contre-jour (corps, anneau, panneaux)."""
    d = ImageDraw.Draw(img, "RGBA")
    s = echelle
    corps = (70, 80, 100, 255)
    panneaux = (35, 45, 70, 255)
    d.rounded_rectangle([cx - 55 * s, cy - 18 * s, cx + 55 * s, cy + 18 * s],
                        radius=12 * s, fill=corps)
    d.ellipse([cx - 88 * s, cy - 12 * s, cx + 88 * s, cy + 12 * s],
              outline=corps, width=max(2, int(5 * s)))
    d.rectangle([cx - 190 * s, cy - 8 * s, cx - 90 * s, cy + 8 * s],
                fill=panneaux)
    d.rectangle([cx + 90 * s, cy - 8 * s, cx + 190 * s, cy + 8 * s],
                fill=panneaux)
    for i in range(4):
        xx = cx - 178 * s + i * 24 * s
        d.line([xx, cy - 8 * s, xx, cy + 8 * s], fill=(20, 28, 45, 255),
               width=max(1, int(1.5 * s)))
        xx = cx + 94 * s + i * 24 * s
        d.line([xx, cy - 8 * s, xx, cy + 8 * s], fill=(20, 28, 45, 255),
               width=max(1, int(1.5 * s)))
    d.line([cx, cy - 18 * s, cx, cy - 40 * s], fill=corps,
           width=max(1, int(2 * s)))
    if lumieres:
        for xx in (-40, 0, 40):
            d.ellipse([cx + xx * s - 2, cy - 3 * s, cx + xx * s + 2,
                       cy + 3 * s], fill=(255, 220, 140, 255))


def battement_de_coeur(duree_s, debut_s, bpm=52):
    """Battements lub-dub (numpy -> wav). Retourne le chemin du wav."""
    sr = 44100
    n = int(duree_s * sr)
    audio = np.zeros(n, np.float32)
    periode = 60.0 / bpm
    t0 = int(debut_s * sr)
    t = 0
    while t0 + int(t * periode * sr) < n - int(0.2 * sr):
        t1 = t0 + int(t * periode * sr)
        for (dt, amp) in ((0.0, 1.0), (0.14, 0.72)):
            debut = t1 + int(dt * sr)
            dure = int(0.13 * sr)
            if debut + dure >= n:
                break
            tt = np.arange(dure) / sr
            env = np.exp(-tt * 22) * amp
            audio[debut:debut + dure] += (np.sin(2 * np.pi * 52 * tt)
                                          + 0.4 * np.sin(2 * np.pi * 88 * tt)
                                          ) * env
        t += 1
    audio = np.clip(audio * 0.55, -1, 1)
    pcm = (audio * 32767).astype("<i2").tobytes()
    wav = wave.open(str(ASSETS / "heartbeat.wav"), "wb")
    wav.setnchannels(1)
    wav.setsampwidth(2)
    wav.setframerate(sr)
    wav.writeframes(pcm)
    wav.close()
    return ASSETS / "heartbeat.wav"


POSITIONS_EXPLOSIONS = [  # fractions du rayon terrestre (dx, dy)
    (0.30, 0.30), (-0.28, 0.12), (0.05, -0.32), (0.48, -0.02),
    (-0.42, -0.30),
]


def scene_terre(frame, k, rng, terre, fond_etoiles, explosions=False):
    cx, cy = W // 2, H // 2 + 10
    diam = 360 + min(k, 120) // 4
    fond = fond_etoiles.copy()
    fond = poser_terre(fond, terre, cx, cy, diam)
    if explosions:
        r_terr = diam // 2
        for i, (fx, fy) in enumerate(POSITIONS_EXPLOSIONS):
            ex = int(cx + fx * r_terr)
            ey = int(cy + fy * r_terr)
            croissance = min(1.0, k / 90) * (0.8 + 0.35 * ((i * 7) % 5) / 5)
            rr = int(10 + 26 * croissance)
            composit_add(fond, sprite_explosion(rr), ex, ey)
        if k % 22 < 3:
            img = Image.fromarray(fond)
            d = ImageDraw.Draw(img, "RGBA")
            d.rectangle([0, 0, W, H], fill=(255, 240, 220, 30))
            fond = np.array(img)
    img = Image.fromarray(fond)
    if frame < 240:
        texte(img, "2027. Orbite terrestre.", 26, 30)
        texte(img, "Essai du Transfert Phénix.", 62, 30)
    elif frame < 540:
        texte(img, "Conflit nucléaire total.", 26, 28)
    return img


def scene_iem(frame, k, rng, terre, fond_etoiles):
    """Onde IEM : anneaux du limbe terrestre vers la camera ; Vigie-1 en
    contre-jour au premier plan, dans le faisceau."""
    cx, cy = W // 2, H // 2 + 20
    fond = fond_etoiles.copy()
    fond = poser_terre(fond, terre, cx, cy + 60, 340)
    img = Image.fromarray(fond)
    d = ImageDraw.Draw(img, "RGBA")
    progres = k / 300
    for i in range(3):
        p = min(1.0, max(0.0, progres * 1.6 - i * 0.25))
        if p <= 0:
            continue
        rr = 170 + p * 900
        ep = max(1, int(18 * (1 - p)))
        alpha = int(210 * (1 - p * 0.85))
        d.ellipse([cx - rr * 1.35, cy + 60 - rr * 0.5,
                   cx + rr * 1.35, cy + 60 + rr * 0.5],
                  outline=(110, 180, 255, alpha), width=ep)
    texte(img, "L'onde IEM se propage.", 26, 26)
    station_vigie(img, cx, 300, echelle=0.8 + 0.4 * progres)
    texte(img, "Station Vigie-1 — dans le faisceau.", 398, 16, alpha=170)
    return img


def scene_transfert(frame, k, rng, fond_etoiles):
    img = Image.fromarray(fond_etoiles.copy())
    d = ImageDraw.Draw(img, "RGBA")
    p = k / 210
    cx = W * (0.15 + 0.7 * p)
    for i in range(5):
        rr = 50 + i * 26
        d.arc([cx - rr, H // 2 - rr, cx + rr, H // 2 + rr],
              -55 + p * 320, 55 + p * 320, fill=(195, 125, 255), width=4)
    d.line([0, H // 2, cx + 30, H // 2], fill=(245, 235, 255), width=2)
    texte(img, "Transfert auto-déclenché.", 26, 26)
    return img


def scene_noir(frame, k, rng):
    img = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    if k > 40:
        texte(img, "…", H // 2 - 20, 40, alpha=140)
    return img


def scene_fusion(frame, k, rng, terre, fond_etoiles):
    """Terre en fusion : photo recoloree (LUT incandescente) + failles."""
    lum = np.array(Image.fromarray(terre).convert("L"))
    lut_r = np.clip(lum.astype(np.float32) * 2.2 + 40, 0, 255).astype(np.uint8)
    lut_g = np.clip(lum.astype(np.float32) * 1.15, 0, 255).astype(np.uint8)
    lut_b = np.clip(lum.astype(np.float32) * 0.45, 0, 255).astype(np.uint8)
    fusion = np.stack([lut_r, lut_g, lut_b], -1)
    rng2 = np.random.default_rng(3)
    bruit = rng2.random((360, 360, 1)).astype(np.float32)
    try:
        from scipy import ndimage as _ndi
        bruit = _ndi.gaussian_filter(bruit, 4)
    except Exception:
        pass
    failles = np.clip((bruit > 0.60).astype(np.float32) * 1.6, 0, 1)
    blanc = np.array([255, 240, 190], np.float32)
    fusion = np.clip(fusion * (1 - failles * 0.55)
                     + blanc * failles * 0.55, 0, 255).astype(np.uint8)
    # vignette : le limbe de la photo (nuages blancs) sort blanc apres LUT ;
    # assombri pour que la couronne orange du halo prenne le relais
    yyv, xxv = np.mgrid[0:360, 0:360]
    dv = np.sqrt((xxv - 180) ** 2 + (yyv - 180) ** 2) / 180.0
    vignette = np.clip(1.0 - np.clip((dv - 0.75) / 0.25, 0, 1) * 0.8,
                       0.2, 1.0)[:, :, None]
    fusion = np.clip(fusion.astype(np.float32) * vignette, 0, 255).astype(
        np.uint8)

    cx, cy = W // 2, H // 2 + 10
    fond = fond_etoiles.copy()
    # glow atmospherique orange plein cadre (disque flou additif)
    masque = Image.new("L", (W, H), 0)
    dm = ImageDraw.Draw(masque)
    dm.ellipse([cx - 184, cy - 184, cx + 184, cy + 184], fill=60)
    masque = masque.filter(ImageFilter.GaussianBlur(12))
    halo = np.array(masque).astype(np.float32)[:, :, None]
    teinte = np.array([255, 130, 40], np.float32)
    arr = np.clip(fond.astype(np.float32) + teinte * halo, 0, 255)
    fond = arr.astype(np.uint8)
    fond = poser_terre(fond, fusion, cx, cy, 360)
    img = Image.fromarray(fond)
    station_vigie(img, cx - 210, 120, echelle=0.55)
    if k > 90:
        # bandeau sombre : le texte ne se perd pas dans la couronne
        d = ImageDraw.Draw(img, "RGBA")
        d.rectangle([0, 24, W, 66], fill=(0, 0, 0, 150))
        texte(img, "Des millions d'années ont passé.", 28, 30)
    return img


def scene_attente(frame, k, rng, fond_etoiles):
    img = Image.fromarray(fond_etoiles.copy())
    texte(img, "Protocole Phénix : en attente.", 130, 32)
    texte(img, "Ce que nous trouverons à notre retour…", 180, 26)
    texte(img, "personne ne le sait.", 214, 26)
    return img


def rendu_frame(frame, rng, terre, fond_etoiles):
    for i, (d0, d1) in enumerate(DUREES):
        if d0 * FPS <= frame < d1 * FPS:
            k = frame - d0 * FPS
            if i == 0:
                return scene_terre(frame, k, rng, terre, fond_etoiles)
            if i == 1:
                return scene_terre(frame, k, rng, terre, fond_etoiles,
                                   explosions=True)
            if i == 2:
                return scene_iem(frame, k, rng, terre, fond_etoiles)
            if i == 3:
                return scene_transfert(frame, k, rng, fond_etoiles)
            if i == 4:
                return scene_noir(frame, k, rng)
            if i == 5:
                return scene_fusion(frame, k, rng, terre, fond_etoiles)
    return scene_attente(frame, 0, rng, fond_etoiles)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default=r"C:/Dev/Frontier-FR")
    args = ap.parse_args()

    ffmpeg = next(
        Path(p).joinpath("ffmpeg.exe") for p in [
            r"C:/Users/David/AppData/Local/Microsoft/WinGet/Packages/"
            r"Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/"
            r"ffmpeg-9.0-full_build/bin",
        ] if Path(p).joinpath("ffmpeg.exe").is_file())

    terre = charger_terre()
    rng = np.random.default_rng(42)
    fond_etoiles = etoiles_fond(rng)

    total = DUREES[-1][1] * FPS
    assets = Path(args.scenario) / "Extras" / "Assets"
    assets.mkdir(parents=True, exist_ok=True)
    webm = (assets / "Phenix_Intro.mp4").with_suffix(".webm")

    proc = subprocess.Popen(
        [str(ffmpeg), "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "pipe:0",
         "-c:v", "libvpx", "-b:v", "3M", "-auto-alt-ref", "0",
         str(webm)],
        stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)

    for frame in range(total):
        img = rendu_frame(frame, rng, terre, fond_etoiles)
        proc.stdin.write(img.tobytes())
        if frame % 300 == 0:
            print(f"frame {frame}/{total}", file=sys.stderr)
    proc.stdin.close()
    proc.wait()

    # audio : battement de coeur pendant la phase noire (35-40 s)
    wav = battement_de_coeur(DUREES[-1][1], 34.5)

    mp4 = webm.with_suffix(".mp4")
    # le mux AUDIO reste en conteneur webm : vp8 refuse le mp4 meme en copy
    final = webm.with_name("Phenix_av.webm")
    subprocess.run(
        [str(ffmpeg), "-y", "-i", str(webm), "-i", str(wav),
         "-c:v", "copy", "-c:a", "libvorbis", "-b:a", "96k",
         str(final)],
        check=True, capture_output=True)
    final.replace(mp4)
    webm.unlink()
    print(f"{mp4} : {mp4.stat().st_size / 1e6:.1f} Mo, {total} frames")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
