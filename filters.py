from PIL import (
    Image,
    ImageEnhance,
    ImageFilter,
    ImageChops,
    ImageOps,
)


def apply_gradient(image, top_color, bottom_color, opacity=45):
    """Apply a vertical color gradient."""
    width, height = image.size

    gradient = Image.new("RGB", (1, height))
    colors = []

    for y in range(height):
        amount = y / max(height - 1, 1)

        color = tuple(
            int(top_color[i] * (1 - amount) + bottom_color[i] * amount)
            for i in range(3)
        )

        colors.append(color)

    gradient.putdata(colors)
    gradient = gradient.resize((width, height))

    overlay = gradient.convert("RGBA")
    overlay.putalpha(opacity)

    return Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")


def add_grain(image, intensity=12):
    """Add subtle film grain."""
    noise = Image.effect_noise(image.size, 45).convert("L")
    noise = ImageEnhance.Contrast(noise).enhance(1.5)

    noise_rgb = Image.merge("RGB", (noise, noise, noise))

    # Blend subtle noise into the photograph.
    return Image.blend(image, noise_rgb, intensity / 100)


def apply_filter(image, filter_name="original"):
    image = image.convert("RGB")

    # ORIGINAL
    if filter_name == "original":
        return image

    # RIO
    elif filter_name == "rio":
        image = apply_gradient(image, (75, 130, 205), (245, 130, 145), 45)

        image = ImageEnhance.Color(image).enhance(1.25)
        image = ImageEnhance.Contrast(image).enhance(1.12)
        image = ImageEnhance.Brightness(image).enhance(1.03)

        return image

    # Y2K DREAM
    elif filter_name == "y2k":
        image = ImageEnhance.Color(image).enhance(1.35)
        image = ImageEnhance.Brightness(image).enhance(1.08)
        image = ImageEnhance.Contrast(image).enhance(0.92)

        image = apply_gradient(image, (180, 195, 255), (255, 160, 210), 30)

        glow = image.filter(ImageFilter.GaussianBlur(radius=5))
        image = Image.blend(image, glow, 0.12)

        return image

    # DISPOSABLE CAMERA
    elif filter_name == "disposable":
        image = ImageEnhance.Color(image).enhance(1.25)
        image = ImageEnhance.Contrast(image).enhance(1.22)
        image = ImageEnhance.Brightness(image).enhance(1.08)

        image = apply_gradient(image, (255, 220, 170), (190, 100, 70), 25)

        image = add_grain(image, 12)

        return image

    # VHS
    elif filter_name == "vhs":
        image = ImageEnhance.Color(image).enhance(0.8)
        image = ImageEnhance.Contrast(image).enhance(0.9)

        image = apply_gradient(image, (80, 110, 155), (130, 90, 130), 35)

        image = add_grain(image, 9)

        return image

    # CYBERPOP
    elif filter_name == "cyberpop":
        image = ImageEnhance.Color(image).enhance(1.65)
        image = ImageEnhance.Contrast(image).enhance(1.2)

        image = apply_gradient(image, (50, 120, 255), (255, 65, 175), 40)

        return image

    # BLACK AND WHITE
    elif filter_name == "bw":
        image = ImageOps.grayscale(image)
        image = ImageEnhance.Contrast(image).enhance(1.3)

        return image.convert("RGB")

    return image
