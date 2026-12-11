# Project agent skills

## Anatomy

The Anatomy agent skill is pinned as a Git submodule at `.agents/skills/anatomy` from https://github.com/wheresryan22/anatomy.

Initialize it when cloning the project with:

```bash
git clone --recurse-submodules https://github.com/OperaLirico/Opera-Lirico.git
```

If the repository is already cloned:

```bash
git submodule update --init --recursive
```

The upstream skill is MIT-licensed. Its instructions and toolkit are maintained in the upstream repository; this project pins a specific upstream commit so updates can be reviewed deliberately.

## REA reverse engineering

The OperaLab-specific REA workflow is maintained at `.agents/skills/rea-reverse-engineering/SKILL.md`. It guides authorized research of external app/site behavior, evidence capture, reconstruction planning, and verification.

The project skill is based on the official REA project at https://github.com/morluto/rea. Local MCP registration is separate; see `.agents/skills/rea-reverse-engineering/references/mcp-setup.md`.


## REA Research Lab

The reusable, cross-project research method is maintained at `.agents/skills/rea-research-lab/SKILL.md`. It defines the Research → Evidence → Architecture → Development → Quality → Stewardship workflow and supports authorized research across web, app, JavaScript/Electron, native, Android, runtime, network, firmware, and package targets.

Operating guide and templates: `docs/rea-research-lab/`. The daily upstream watch checks official GitHub release, npm package, and Skill metadata drift; it does not update the user's local MCP runtime.

## OperaLab product design

The project-specific product, information architecture, visual-system, implementation, and QA rules are maintained in `.agents/skills/operalab-product-design/SKILL.md`.

References and reusable templates are stored beside the Skill. Use this Skill before changing any user-facing OperaLab page.

## Upstream frontend design

`.agents/skills/frontend-design/` contains the unmodified Anthropic `frontend-design` Skill and its Apache-2.0 license, pinned to a reviewed upstream commit. It is an optional visual-design aid; the OperaLab-specific Skill takes precedence for product architecture, data trust, and project constraints.

See `docs/product/skill-research-register-2026-12-10.md` for the reviewed sources and adoption decisions.

## AI tool intake

`.agents/skills/ai-tool-intake/SKILL.md` guides source, license, permissions,
data-flow, and isolated-trial reviews before adopting external AI tools, agent
skills, plugins, or MCP servers. The latest candidate decisions are recorded in
`docs/product/ai-tooling-review-2026-12-11.md`.

## OperaLab product design

Project-specific product, information architecture, visual-system, implementation and QA rules live in `.agents/skills/operalab-product-design/SKILL.md`. Use this Skill before changing any user-facing OperaLab page.

## Upstream frontend design

`.agents/skills/frontend-design/` contains the unmodified Anthropic `frontend-design` Skill and its Apache-2.0 license, pinned to a reviewed upstream commit. The OperaLab-specific Skill takes precedence for product architecture, data trust and project constraints.

See `docs/product/skill-research-register-2026-12-10.md` for reviewed sources and adoption decisions.

