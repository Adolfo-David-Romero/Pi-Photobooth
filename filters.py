
from PIL import Image, ImageEnhance


def apply_filter(image, filter_name="original"):
    """Apply a selected filter to a PIL image."""

    image = image.convert("RGB")

    if filter_name == "original":
        return image

    elif filter_name == "rio":
        width, height = image.size

        stops = [
            (0.0, (75, 130, 205)),
            (0.5, (155, 105, 175)),
            (1.0, (245, 130, 125)),
        ]

        colors = []

        for y in range(height):
            position = y / max(height - 1, 1)

            for i in range(len(stops) - 1):
                if stops[i][0] <= position <= stops[i + 1][0]:
                    start_pos, start_color = stops[i]
                    end_pos, end_color = stops[i + 1]

                    amount = (
                        (position - start_pos) /
                        (end_pos - start_pos)
                    )

                    color = tuple(
                        int(start_color[c] * (1 - amount) +
                            end_color[c] * amount)
                        for c in range(3)
                    )

                    colors.append(color)
                    break

        gradient = Image.new("RGB", (1, height))
        gradient.putdata(colors)
        gradient = gradient.resize((width, height))

        overlay = gradient.convert("RGBA")
        overlay.putalpha(45)

        image = Image.alpha_composite(
            image.convert("RGBA"),
            overlay
        ).convert("RGB")

        image = ImageEnhance.Color(image).enhance(1.2)
        image = ImageEnhance.Contrast(image).enhance(1.12)
        image = ImageEnhance.Brightness(image).enhance(1.03)

        return image

    else:
        return image
