# Design

## Theme

Light

## Color Palette

- **Brand**: `#1e3a5f` (deep navy — primary actions, headings)
- **Brand Light**: `#e8edf4` (tinted brand — hover states, light backgrounds)
- **Bg**: `#f4f6f9` (cool light gray — page background)
- **Surface**: `#ffffff` (white — cards, modals)
- **Ink**: `#1a1a2e` (near-black — body text)
- **Ink Muted**: `#6b7280` (gray — secondary text, placeholders)
- **Border**: `#e2e6ec` (light border — card outlines, dividers)
- **Accent**: `#2a7a72` (teal — success states, confirm actions)
- **Accent Light**: `#e0f0ec` (light teal — success backgrounds)
- **Warning**: `#d68a00` (amber — "coming soon" badges)
- **Error**: `#dc2626` (red — error messages)

## Typography

- **Family**: `-apple-system, "Segoe UI", "Noto Sans SC", sans-serif`
- **Headings**: 600 weight, `#1a1a2e`
- **Body**: 400 weight, `#1a1a2e`, 15px base
- **Small**: 13px, `#6b7280`
- **Scale**: 14px / 16px / 20px / 24px / 30px

## Spacing

- **4px** base unit
- Card padding: 24px
- Section gap: 20px
- Grid gap: 16px

## Components

### Cards
- Background: `#ffffff`
- Border: 1px solid `#e2e6ec`
- Radius: 12px
- Shadow: `0 1px 4px rgba(0,0,0,.04)`
- Hover: `translateY(-3px)`, shadow `0 8px 24px rgba(0,0,0,.06)`

### Buttons
- Primary: `#1e3a5f`, white text, 10px radius
- Success: `#2a7a72`, white text
- Secondary: `#f0f2f5`, `#555` text, light hover
- Disabled: opacity 0.35

### File Upload Zones
- Dashed border `#d0d5e0`, radius 10px
- Background `#fafbfc` on default, `#f0f4ff` on hover
- Border turns `#1e3a5f` on hover, `#2a7a72` when file selected

### Steps Indicator
- 5-step horizontal bar
- Inactive: `#e2e6ec` bg, `#999` text
- Active: `#1e3a5f` gradient, white text
- Done: `#555` text, green checkmark

## Motion

- Page transitions: 0.3s ease-out power3
- Card entrance: fade + translateY 0.4s staggered
- Progress bar: width 0.5s ease-out
- Error messages: fade 0.25s, auto-dismiss 6s
- Reduced motion: respect `prefers-reduced-motion: reduce`
