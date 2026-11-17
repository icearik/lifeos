from pathlib import Path
import re

root = Path.cwd()
required = ['compose.yaml','compose.analytics.yaml','compose.sprint4.yaml','README.md','.github/workflows/ci.yml']
missing = [x for x in required if not (root/x).is_file()]
if missing:
    raise SystemExit('Run from LifeOS root. Missing: '+', '.join(missing))

# Keep original compose service definitions verbatim, with only necessary paths/volumes merged.
base=(root/'compose.yaml').read_text()
assert '\nvolumes:\n' in base and '\nservices:\n' in base
base_head,base_vol=base.rsplit('\nvolumes:\n',1)
assert 'postgres_data:' in base_vol
analytics=(root/'compose.analytics.yaml').read_text()
dagster=(root/'compose.sprint4.yaml').read_text()
assert analytics.startswith('services:\n  dbt:')
assert dagster.startswith('services:\n  dagster:')
assert '\nvolumes:\n  dagster_state:' in dagster
# Extract exact services, avoiding overlay-level services and volumes headings.
dbt_service=analytics[len('services:\n'):].rstrip()
dagster_service=dagster[len('services:\n'):].split('\nvolumes:\n',1)[0].rstrip()
# Base API needs data mount for the existing CSV import CLI and tests.
if ' - ./data/synthetic:/data/synthetic:ro' not in base_head:
    base_head=base_head.replace('      - ./scripts:/scripts:ro', '      - ./scripts:/scripts:ro\n      - ./scripts:/code/scripts:ro\n      - ./data/synthetic:/data/synthetic:ro')
if '      - ./apps/api/tests:/code/tests:ro' not in base_head:
    base_head=base_head.replace('      - ./apps/api/app:/code/app','      - ./apps/api/app:/code/app\n      - ./apps/api/tests:/code/tests:ro')
# Compose interpolation must match defaults in the base service; otherwise dbt and Dagster
# can receive empty credentials when .env does not define all variables.
for key,default in [('POSTGRES_USER','lifeos'),('POSTGRES_PASSWORD','lifeos_dev_password'),('POSTGRES_DB','lifeos')]:
    dbt_service=dbt_service.replace('${'+key+'}', '${'+key+':-'+default+'}')
    dagster_service=dagster_service.replace('${'+key+'}', '${'+key+':-'+default+'}')
compose=base_head.rstrip()+'\n\n'+dbt_service+'\n\n'+dagster_service+'\n\nvolumes:\n  postgres_data:\n  dagster_state:\n'
(root/'compose.yaml').write_text(compose)

mapping={'README_SPRINT2.md':'sprint-02.md','README_SPRINT2_1.md':'sprint-02-1.md','README_SPRINT3.md':'sprint-03.md','README_SPRINT4.md':'sprint-04.md'}
docs=root/'docs/sprints'; docs.mkdir(parents=True,exist_ok=True)
for old,new in mapping.items():
    src=root/old; dest=docs/new
    if src.exists():
        if dest.exists(): raise SystemExit(f'Refusing to overwrite {dest}')
        src.rename(dest)

# Update existing references in docs, including historic commands that no longer work.
for f in [root/'README.md',*docs.glob('*.md')]:
    content=f.read_text()
    content=content.replace('compose.sprint3.yaml','compose.yaml').replace('compose.analytics.yaml','compose.yaml').replace('compose.sprint4.yaml','compose.yaml')
    content=re.sub(r'docker compose -f compose\.yaml -f compose\.yaml', 'docker compose',content)
    content=content.replace('README_SPRINT2_1.md','docs/sprints/sprint-02-1.md').replace('README_SPRINT2.md','docs/sprints/sprint-02.md').replace('README_SPRINT3.md','docs/sprints/sprint-03.md').replace('README_SPRINT4.md','docs/sprints/sprint-04.md')
    content=re.sub(r'\bunzip -o ~/Downloads/lifeos_sprint\S+_patch\.zip -d \.\n?', '',content)
    f.write_text(content)

readme=root/'README.md'; content=readme.read_text()
content=content.replace('├── compose.yaml\n├── compose.yaml\n├── compose.yaml','├── compose.yaml')
content=content.replace('The Sprint 2 patch also supplies `compose.sprint2.override.yaml` for local bind mounts. If using it, copy or merge it into `compose.override.yaml` without dropping any existing overrides.', 'The unified `compose.yaml` includes the API test, script, and synthetic CSV mounts. Separate sprint Compose overlays are no longer required.')
content=content.replace('assuming the Sprint 2 bind mount exposes `data/synthetic` as `/data/synthetic` in the API container','the unified Compose file mounts `data/synthetic` at `/data/synthetic` in the API container')
content=content.replace('If tests or scripts aren\'t mounted into the container, rebuild the API image and verify `scripts` is importable.', 'The unified Compose file mounts the API tests and scripts for local development.')
content=content.replace('└── README.md','├── docs/sprints/               # Historical sprint implementation guides\n└── README.md')
anchor='## Sprint history'
insert='''## Compose commands (unified configuration)

All services are defined in `compose.yaml`. PostgreSQL and FastAPI start by default;
analytics and orchestration use opt-in profiles.

```bash
# PostgreSQL + API
docker compose up -d --build

# One-off dbt command (the analytics profile is selected automatically)
docker compose run --rm dbt build

# Dagster UI + database (Dagster stays opt-in)
docker compose --profile orchestration up -d --build db dagster

# Validate merged configuration
docker compose config --quiet
```

Sprint implementation guides: [Sprint 2](docs/sprints/sprint-02.md),
[Sprint 2.1](docs/sprints/sprint-02-1.md),
[Sprint 3](docs/sprints/sprint-03.md), and
[Sprint 4](docs/sprints/sprint-04.md).

'''
if '## Compose commands (unified configuration)' not in content: content=content.replace(anchor,insert+anchor)
readme.write_text(content)

# Keep CI's existing tests and add a Compose validation check without relying on a committed .env.
ci=root/'.github/workflows/ci.yml'; y=ci.read_text()
step='''      - name: Validate unified Docker Compose configuration
        run: |
          printf 'POSTGRES_USER=lifeos\\nPOSTGRES_PASSWORD=ci_compose_only\\nPOSTGRES_DB=lifeos\\n' > .env
          docker compose config --quiet
          docker compose --profile analytics config --quiet
          docker compose --profile orchestration config --quiet
          rm .env
'''
if 'Validate unified Docker Compose configuration' not in y:
    y=y.replace('      - name: Install dependencies\n',step+'      - name: Install dependencies\n')
ci.write_text(y)
for name in ['compose.analytics.yaml','compose.sprint4.yaml']:
    (root/name).unlink()
print('Refactor complete. Review git diff, then run docker compose config --quiet.')
