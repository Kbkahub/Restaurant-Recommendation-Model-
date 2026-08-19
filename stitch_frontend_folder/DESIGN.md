---
name: Table & Taste
colors:
  surface: '#fff8f5'
  surface-dim: '#e0d8d5'
  surface-bright: '#fff8f5'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#faf2ee'
  surface-container: '#f4ece8'
  surface-container-high: '#eee7e3'
  surface-container-highest: '#e9e1dd'
  on-surface: '#1e1b19'
  on-surface-variant: '#56423d'
  inverse-surface: '#33302d'
  inverse-on-surface: '#f7efeb'
  outline: '#89726c'
  outline-variant: '#ddc0b9'
  surface-tint: '#9f4125'
  primary: '#9c3e23'
  on-primary: '#ffffff'
  primary-container: '#bc5638'
  on-primary-container: '#fffbff'
  inverse-primary: '#ffb5a0'
  secondary: '#755b00'
  on-secondary: '#ffffff'
  secondary-container: '#fed255'
  on-secondary-container: '#735a00'
  tertiary: '#615b54'
  on-tertiary: '#ffffff'
  tertiary-container: '#7a746c'
  on-tertiary-container: '#fffbff'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#ffdbd1'
  primary-fixed-dim: '#ffb5a0'
  on-primary-fixed: '#3b0900'
  on-primary-fixed-variant: '#802a10'
  secondary-fixed: '#ffe08e'
  secondary-fixed-dim: '#ecc246'
  on-secondary-fixed: '#241a00'
  on-secondary-fixed-variant: '#584400'
  tertiary-fixed: '#eae1d8'
  tertiary-fixed-dim: '#cdc5bd'
  on-tertiary-fixed: '#1f1b16'
  on-tertiary-fixed-variant: '#4b4640'
  background: '#fff8f5'
  on-background: '#1e1b19'
  surface-variant: '#e9e1dd'
typography:
  display-lg:
    fontFamily: Playfair Display
    fontSize: 48px
    fontWeight: '700'
    lineHeight: 56px
    letterSpacing: -0.02em
  display-lg-mobile:
    fontFamily: Playfair Display
    fontSize: 32px
    fontWeight: '700'
    lineHeight: 40px
    letterSpacing: -0.01em
  headline-md:
    fontFamily: Playfair Display
    fontSize: 32px
    fontWeight: '600'
    lineHeight: 40px
  headline-sm:
    fontFamily: Playfair Display
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
  body-lg:
    fontFamily: Source Sans 3
    fontSize: 18px
    fontWeight: '400'
    lineHeight: 28px
  body-md:
    fontFamily: Source Sans 3
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 24px
  label-md:
    fontFamily: Source Sans 3
    fontSize: 14px
    fontWeight: '600'
    lineHeight: 20px
    letterSpacing: 0.05em
  label-sm:
    fontFamily: Source Sans 3
    fontSize: 12px
    fontWeight: '600'
    lineHeight: 16px
    letterSpacing: 0.03em
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  container-max: 1280px
  gutter: 24px
  margin-desktop: 64px
  margin-mobile: 20px
  stack-sm: 8px
  stack-md: 16px
  stack-lg: 32px
  section-gap: 80px
---

## Brand & Style

This design system is built on a **Restaurant-Editorial** aesthetic, bridging the gap between high-end culinary journalism and modern digital utility. The personality is warm, authoritative, and sophisticated, avoiding the sterile "SaaS" look in favor of a "printed-matter" feel.

The design utilizes a **Minimalist-Editorial** style characterized by:
- A warm, paper-inspired foundation that reduces eye strain and feels tactile.
- High-contrast serif typography that evokes the feeling of a prestige food magazine.
- Generous whitespace that allows high-quality food photography to take center stage.
- A sophisticated color palette that prioritizes "ink" and "paper" over digital grays.

## Colors

The palette is rooted in organic, earthy tones that satisfy WCAG AA contrast requirements while maintaining a warm atmosphere.

- **Primary (Terracotta):** Reserved for high-priority actions, ranking badges, and active states. It provides a savory, appetizing energy.
- **Secondary (Gold):** Specifically for ratings and "best of" accolades, signifying quality and prestige.
- **Neutral/Ink:** A deep charcoal, softer than pure black, providing a classic "printed ink" feel for typography.
- **Muted (Taupe):** Used for metadata, borders, and secondary descriptions to maintain hierarchy without clutter.
- **Foundation:** The background uses a "Warm Paper" (#F6F0E8) to establish the editorial context, while "Ivory White" (#FFFFFF) surfaces provide elevation and focus.

## Typography

The typography system relies on a high-contrast pairing:
- **Playfair Display** handles all "Editorial" moments—restaurant names, section headers, and pull quotes. It should be set with tight letter-spacing in larger sizes to mimic professional typesetting.
- **Source Sans 3** provides the "Utility" layer—menus, addresses, AI-generated descriptions, and interface controls. It is chosen for its humanist qualities and exceptional legibility at small sizes.

**Hierarchy Rules:**
- Use `display-lg` for hero restaurant titles.
- Use `label-md` (uppercase) for category tags and small overline titles to create a distinct rhythmic break from body text.

## Layout & Spacing

The layout follows a **Fluid Grid** philosophy with generous margins to mimic the layout of a physical magazine.

- **Desktop:** 12-column grid with a maximum container width of 1280px. High-priority content (like a featured restaurant) should often span 8 columns to allow for a large "white space" sidebar or secondary imagery.
- **Mobile:** Single column with 20px side margins. 
- **Vertical Rhythm:** Use the `section-gap` (80px) between major content blocks (e.g., between "Trending Near You" and "Editor's Choice") to ensure the UI feels unhurried and premium.

## Elevation & Depth

This system avoids heavy shadows and floating effects to maintain its grounded, editorial feel. 

- **Level 0 (Background):** #F6F0E8. The canvas.
- **Level 1 (Surface):** #FFFFFF cards. These use a very soft, diffused shadow (`0px 4px 20px rgba(28, 25, 23, 0.06)`) to appear as if paper is gently resting on the surface.
- **Interactions:** On hover, cards should not lift significantly. Instead, they should utilize a subtle 1px border stroke of the `Primary` color or a slight deepening of the shadow.
- **Overlays:** Modals and menus use a Backdrop Blur (20px) with a 60% opacity of the background color to maintain the warm tone while blurring the content beneath.

## Shapes

The shape language is "Soft-Modern." Sharp corners are avoided to keep the brand approachable and friendly.

- **Cards and Containers:** Use a 20px corner radius (`rounded-xl` equivalent).
- **Buttons and Inputs:** Use an 8px corner radius (`rounded-md`) to distinguish interactive elements from structural containers.
- **Imagery:** Restaurant photos should always use the same 20px radius as their parent containers to maintain a cohesive "nested" look.

## Components

### Buttons
- **Primary:** Terracotta (#C45C3E) background with White text. Bold, sans-serif labels. 
- **Secondary:** Transparent background with an Ink (#1C1917) 1px border. 
- **Ghost:** Taupe (#716B64) text for low-priority actions like "Cancel" or "View More."

### Cards
Restaurant cards are the core of the experience. They must feature a large image (16:9 or 4:3), followed by a Serif title and a row of Sans-serif metadata (Price, Cuisine, Distance). The "Rank Badge" (e.g., #1) should be a small, solid Terracotta circle or pill in the top-left corner of the image.

### Chips & Badges
Used for cuisine types (e.g., "French," "Cocktails"). These should be styled with the Warm Paper background (#F6F0E8) and Taupe text, using a 100px pill radius.

### Input Fields
Inputs should have a white background and a subtle 1px border in Taupe. On focus, the border transitions to Terracotta. Use `Source Sans 3` for all user input to ensure clarity.

### Rating Stars
Use the Gold (#C9A227) color. Stars should be clean, geometric shapes with a small gap between them. For fractional ratings, use a half-fill of the Gold color rather than a different icon.

### AI Discovery Bar
A prominent search/chat component. It should be styled as a floating white surface with a "Soft" shadow, using a serif placeholder text to invite conversational prompts (e.g., *"Find me a romantic spot for pasta nearby..."*).