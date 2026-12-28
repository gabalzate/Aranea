# Vendored browser libraries

## Cytoscape.js

- **Version:** 3.30.2 (stable 3.x release)
- **Source:** https://unpkg.com/cytoscape@3.30.2/dist/cytoscape.min.js
- **File:** `cytoscape.min.js`
- **SHA-256:** `83e8c54a6bec655bfd81df07df605649c268af69aeca67a5ea2da54ea42dac81`
- **License:** MIT; the upstream copyright and license notice is preserved in the minified file.

The ontology graph loads this local file through Django's `{% static %}` tag. No runtime CDN request is required.
