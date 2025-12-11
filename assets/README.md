# Assets Directory Structure

This directory contains all the visual assets used by the Whop Community Bot.

## Directory Structure:
```
assets/
├── banner.png          # Main banner image for profile backgrounds
├── badges/             # Badge images directory
│   ├── 1.png          # Bronze badge
│   ├── 2.png          # Silver badge  
│   ├── 3.png          # Gold badge
│   ├── 4.png          # Platinum badge
│   └── 5.png          # Apex Reseller badge
└── font/               # Font files directory
    ├── font.ttf        # Main font file
    └── font-bold.ttf   # Bold font file (optional)
```

## Asset Requirements:

### Banner Image (banner.png):
- Should be a wide banner with various money/commerce themed elements
- Recommended size: 1280x400 or similar aspect ratio
- Will be resized to fit profile dimensions
- Should have space for text overlay

### Badge Images (badges/):
- Each badge should be a square image
- Recommended size: 256x256 or higher
- Should show hooded figures with dollar signs
- Different colors for each tier:
  - Bronze (brown)
  - Silver (gray) 
  - Gold (yellow)
  - Platinum (blue/white)
  - Apex Reseller (orange/red with glow)

### Font Files (font/):
- Main font should be a clean sans-serif
- Should support regular and bold weights
- Recommended formats: .ttf or .otf

## Usage:
The bot will automatically load these assets when generating profile images.
Make sure all files are in the correct locations and formats.
