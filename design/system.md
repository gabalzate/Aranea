# ARANEA · Sistema visual

Tema oscuro. Las tablas recogen las variables de `:root`; las demás medidas y colores son valores locales de los selectores indicados.

## Colores

| Variable | Valor | Uso | Fuente |
| --- | --- | --- | --- |
| `--bg` | `#0a0a0c` | Fondo general | `static/css/aranea.css` |
| `--panel` | `#121216` | Paneles y listas | `static/css/aranea.css` |
| `--panel-raised` | `#17171c` | Operaciones y cabeceras de tabla | `static/css/aranea.css` |
| `--ink` | `#f4f4f2` | Texto principal | `static/css/aranea.css` |
| `--muted` | `#9a9aa2` | Ayudas y metadatos | `static/css/aranea.css` |
| `--line` | `#26262c` | Separadores | `static/css/aranea.css` |
| `--line-strong` | `#46464f` | Bordes de campos | `static/css/aranea.css` |
| `--mint` | `#2fe6a0` | Acción principal y selección | `static/css/aranea.css` |
| `--mint-soft` | `#8ff5c9` | Enlaces, etiquetas y foco | `static/css/aranea.css` |
| `--success-led` | `#39d07a` | Indicador de éxito | `static/css/aranea.css` |
| `--success-text` | `#7ee2a0` | Texto de éxito | `static/css/aranea.css` |
| `--danger` | `#ffb4ab` | Errores y acciones destructivas | `static/css/aranea.css` |
| `--danger-bg` | `#2a1418` | Fondo de error | `static/css/aranea.css` |
| `--success-bg` | `#10251b` | Fondo de éxito y sección activa | `static/css/aranea.css` |

En `static/css/aranea.css`: texto del botón principal `#06130e`, borde de peligro `#8f5558`, fondo de campos `#0d0d10` y fila de tabla bajo el puntero `#15151a`.

## Tipografía

| Variable | Valor | Uso | Fuente |
| --- | --- | --- | --- |
| `--grot` | `"Helvetica Neue", Helvetica, Arial, sans-serif` | Cuerpo y subtítulos | `static/css/aranea.css` |
| `--serif` | `Georgia, "Times New Roman", Times, serif` | Título principal | `static/css/aranea.css` |
| `--mono` | `ui-monospace, "SF Mono", Menlo, Consolas, monospace` | Etiquetas, datos y acciones | `static/css/aranea.css` |

Escala de `static/css/aranea.css`:

- `h1`: peso 500, interlínea 1.08, `clamp(2.5rem, 6vw, 4rem)`. En `.page-header`: `clamp(2.25rem, 5vw, 3.6rem)`.
- `h2`: `clamp(1.35rem, 2vw, 1.7rem)`; `h3`: 1.05rem; `h4`: 0.95rem.
- `body`: 16px/1.55; `.lede`: 17px/1.65 (15px en cabecera); `.helptext`: 13px.
- `label`, `.meta` y botones: 12px; `.kicker`: 11px en mayúsculas.

## Espaciado y distribución

| Variable | Valor | Uso | Fuente |
| --- | --- | --- | --- |
| `--content-width` | `1240px` | Ancho máximo del contenido | `static/css/aranea.css` |

Reglas de `static/css/aranea.css`:

- `.site-shell` centrado: relleno 26px 40px 64px. Hasta 760px: 20px 20px 48px. Hasta 520px: laterales de 16px.
- `.panel`: relleno de 24px y margen inferior de 26px. En `.operacion`: 20px y 22px. Hasta 520px ambos usan 17px de relleno.
- `.compare-grid`: dos columnas separadas por 20px; una hasta 760px. `.actions`: separación de 10px entre filas y 14px entre acciones.

## Radios

`static/css/aranea.css`: 2px en botones, campos de texto, selectores y enlaces del taller; 50% en el indicador de éxito.

## Sombras

- `.status-led::before` · `0 0 8px rgb(57 208 122 / 45%)` · halo de éxito · `static/css/aranea.css`.
- `.taller-nav__link--active` · `inset 3px 0 0 var(--mint)` · sección activa · `static/css/aranea.css`.

## Movimiento

En `static/css/aranea.css`, botones y enlaces del taller cambian fondo, borde y texto en paralelo durante `140ms ease`, sin escalonamiento. Con `prefers-reduced-motion: reduce` se anulan animaciones y transiciones y se usa `scroll-behavior: auto`.

## Componentes

Reglas de `static/css/aranea.css`:

- `.section-heading` alinea título e índice por la línea base y separa el contenido con un borde inferior. Cada `.operacion` usa la superficie elevada.
- `label` precede al campo. Altura mínima de 44px en campos de texto y selectores; 120px en `textarea`, ajustable en vertical. Ayuda y errores a 7px del campo.
- `.button`: altura mínima de 42px; variante pequeña de 34px. Las variantes secundaria y de peligro tienen fondo transparente en reposo. El foco visible usa un contorno de 3px separado otros 3px.
- `.messages`: franja izquierda de 3px y texto sobre el fondo del estado. `.empty-state`: borde discontinuo y texto secundario.
