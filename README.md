<div align="center">



<img src="https://github.com/birno/BIRBedrift/raw/main/assets/bir-bedrift-header.jpg?v=2" alt="BIR BEDRIFT Waste Management Operations" width="800" style="border-radius: 10px; box-shadow: 0 4px 8px rgba(0,0,0,0.1);">

</div>

# Bir Bedrift Monorepo
Welcome to Bir Bedrift`s monorepo for ad hoc data science and simulation projects. Each project is independent and self-contained. Please read the readme for guidelines. 

## 🏗️ Repository Structure

```
BIRBedrift/
├── README.md                           # This file - monorepo guidelines
├── .gitignore                          # Global gitignore
├── pyproject.toml                      # Global Python dependencies (if needed)
└── src/
    └── paper_sorting_monte_carlo/     # Current project
        ├── README.md                   # Project-specific documentation
        ├── pyproject.toml              # Project dependencies
        ├── notebooks/                  # Jupyter notebooks
        ├── scenarios/                  # YAML scenario files
        ├── paper_sorting_sim/         # Core Python package
        └── tests/                      # Unit tests
```

## 🚀 Development Workflow

### **Branch Strategy**
- **Feature branches**: `feature/project-name/description`
- **Development branch**: `dev` (integration branch)
- **Main branch**: `main` (production-ready code)

### **Workflow**
1. Create feature branch from `dev`
2. Develop and test locally
3. Push feature branch
4. Create PR to `dev` branch
5. After review, merge to `dev`
6. When ready, create PR from `dev` to `main`

### **Conventional Commits**
All commits must follow conventional commit format:

```
<type>[optional scope]: <description>

[optional body]

[optional footer(s)]
```

**Types:**
- `feat:` - New features
- `fix:` - Bug fixes
- `docs:` - Documentation changes
- `style:` - Code style changes (formatting, etc.)
- `refactor:` - Code refactoring
- `test:` - Adding or updating tests
- `chore:` - Maintenance tasks

**Scope Guidelines:**
- **Always use the project name as the scope** when working on project-specific files
- Use kebab-case for project names (e.g., `paper-sorting-monte-carlo`)
- For monorepo-wide changes, omit the scope

**Examples:**
- `feat(paper-sorting-monte-carlo): add two-level stochastic pricing model`
- `fix(paper-sorting-monte-carlo): resolve composite variable sampling issue`
- `chore(paper-sorting-monte-carlo): reorganize yaml scenario files`
- `docs: update README with monorepo structure` (monorepo-wide change)

## 🔧 Adding New Projects

1. Create new directory: `src/project_name/`
2. Add project-specific `README.md`
3. Add project-specific `pyproject.toml`
4. Follow the same structure as existing projects
5. Update this README if needed

## 🧪 CI/CD Pipeline (Future)

When implemented, the CI/CD pipeline will:

### **Project-Specific Triggers**
- Detect changes in `src/project_name/` paths
- Run tests only for affected projects
- Independent deployment per project

### **Pipeline Stages**
1. **Lint & Format**: Code quality checks
2. **Test**: Run project-specific tests
3. **Build**: Create project artifacts
4. **Deploy**: Deploy to appropriate environment

### **Branch Protection**
- Require PR reviews for `main` branch
- Enforce conventional commit format
- Run CI checks before merge

## 📁 Current Projects

### **paper_sorting_monte_carlo**
Monte Carlo simulation framework for paper sorting facility investment analysis.

**Features:**
- Two-level stochastic pricing model
- Hierarchical cash flow modeling
- YAML-based scenario configuration
- Comprehensive analysis and visualization
- **NEW:** Web-based frontend for stakeholders (Streamlit)

**Quick Start:**

*For developers (Python/Jupyter):*
```bash
cd src/paper_sorting_monte_carlo/
# Follow project-specific README
```

*For stakeholders (Web interface):*
```powershell
cd src/paper_sorting_monte_carlo/frontend
.\start_app.ps1
# Opens web browser with interactive interface
```

See `src/paper_sorting_monte_carlo/frontend/README.md` for complete frontend documentation.

## 🛠️ Development Guidelines

### **Project Independence**
- Each project should be self-contained
- No cross-project dependencies
- Independent testing and documentation

### **Code Quality**
- Follow PEP 8 for Python code
- Use type hints where appropriate
- Write tests for new functionality
- Document public APIs

### **Documentation**
- Each project needs its own README
- Document setup, usage, and examples
- Keep this monorepo README updated

## 📝 Contributing

1. Follow the development workflow
2. Use conventional commits
3. Write tests for new features
4. Update documentation
5. Ensure project independence

---

**Note**: This monorepo is designed for ad hoc projects. Keep projects independent and well-documented for easy maintenance and collaboration.