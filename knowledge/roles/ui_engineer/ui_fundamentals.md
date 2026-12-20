# UI Engineering Fundamentals

## Semantic HTML

Semantic HTML uses elements that describe the meaning and structure of content, such as `main`, `nav`, `button`, and `form`. Native elements provide built-in keyboard behavior and accessibility semantics. Prefer the correct native element before adding custom roles or scripting equivalent interactions.

## Responsive layout

Responsive layout adapts presentation to the available viewport and content. CSS Grid and Flexbox provide flexible layout primitives, while media queries can change layout at meaningful breakpoints. Prefer content-driven sizing and test keyboard access and readable line lengths at narrow and wide viewport sizes.

## Accessibility

Accessible interfaces let people with different abilities perceive, navigate, and operate the UI. Useful practices include semantic controls, visible focus states, text alternatives for meaningful images, sufficient contrast, labels for inputs, and keyboard-operable interactions. Automated checks can find some issues, but manual keyboard and assistive-technology review remains useful.

## Component state

Component state represents values that change over time and affect rendering, such as a selected tab, an input value, or an open dialog. Keep state near the components that own it, and lift it when multiple components need coordinated updates. Server data and transient UI state have different lifecycles and should not be mixed without a clear reason.
