# Diagram sources

Every architecture image in `docs/images/architecture/` is rendered from the Mermaid file with the same name in this folder. To change a diagram, edit the `.mmd` file and re-render it:

```bash
# from docs/
npx -p @mermaid-js/mermaid-cli mmdc -i diagrams/04-component-backend-api.mmd -o images/architecture/04-component-backend-api.svg -b white
npx -p @mermaid-js/mermaid-cli mmdc -i diagrams/04-component-backend-api.mmd -o images/architecture/04-component-backend-api.png -b white -s 2
```

Render everything:

```bash
for f in diagrams/*.mmd; do n=$(basename "$f" .mmd)
  npx -p @mermaid-js/mermaid-cli mmdc -i "$f" -o "images/architecture/$n.svg" -b white
  npx -p @mermaid-js/mermaid-cli mmdc -i "$f" -o "images/architecture/$n.png" -b white -s 2
done
```

Files prefixed with a number are the main system and component views. `seq-*` files are sequence diagrams for individual request flows.
