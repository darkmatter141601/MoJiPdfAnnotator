from PIL import Image, ImageDraw

# Create a simple icon: red document with pen
size = 64
img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
draw = ImageDraw.Draw(img)

# Draw document shape (white page)
draw.rectangle([12, 8, 52, 56], fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), width=2)

# Add some text lines (gray)
for i in range(3):
    y = 18 + i * 8
    draw.line([(18, y), (46, y)], fill=(200, 200, 200, 255), width=2)

# Draw a red pen/pen stroke on top
draw.line([(20, 20), (44, 44)], fill=(229, 57, 53, 255), width=3)

# Save as ICO
img.save('pdf_annotator_icon.ico', format='ICO')
print("Icon generated: pdf_annotator_icon.ico")
