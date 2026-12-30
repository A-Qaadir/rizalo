# Repository structure

```
rizalo/
├── CLAUDE.md                 # Durable instructions for AI assistants
├── README.md
├── PROJECT_STATUS.md
├── MILESTONES.md
├── LICENSE
├── CONTRIBUTING.md
├── SECURITY.md
├── .gitignore
├── .env.example
│
├── frontend/                 # Next.js + React + TypeScript + Tailwind + shadcn/ui
├── backend/                  # FastAPI + SQLAlchemy + Alembic (modular monolith)
├── local-agent/              # Trusted local execution agent
├── workers/                  # Background workers (scan, test, scan security, repair, verify, memory)
├── shared/                   # Shared types and contracts (TS + Python mirror)
│
├── infrastructure/
│   ├── docker/
│   ├── compose/
│   ├── deployment/
│   └── monitoring/
│
├── research/
│   ├── literature-review/
│   ├── competitive-analysis/
│   ├── research-questions/
│   ├── experiments/
│   ├── datasets/
│   └── results/
│
├── docs/
│   ├── product/
│   ├── architecture/
│   ├── architecture-decisions/
│   ├── database/
│   ├── api/
│   ├── security/
│   ├── workflows/
│   ├── design/
│   └── deployment/
│
├── scripts/
└── tests/                    # Cross-cutting integration + E2E tests
```

Rule: change this layout only through an ADR.
