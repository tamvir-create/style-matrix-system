// Tailwind theme (colors used in the markup). Runs only if Tailwind loaded.
if (window.tailwind) {
  tailwind.config = {
    theme: {
      extend: {
        colors: {
          navy: { 950: '#060919', 900: '#0a0f26', 800: '#11183a', 700: '#1a2250' },
          violet: { 400: '#a78bfa', 500: '#8b5cf6', 600: '#7c3aed' },
          magenta: { 400: '#f05cc0', 500: '#e5309f', 600: '#c4207f' },
        },
      },
    },
  };
}
