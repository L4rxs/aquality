# Rule: Estándares de Código
- TypeScript strict: `noImplicitAny`, `strictNullChecks`, `exactOptionalPropertyTypes`
- React: functional components, hooks personalizados, no clases
- Data fetching: 100% TanStack Query. Cero `useEffect` para fetch.
- Estilos: Tailwind utility-first + shadcn/ui componentes base
- Nomenclatura: `PascalCase` componentes, `camelCase` hooks/utils, `kebab-case` archivos
- ESLint + Prettier configurados y ejecutados en pre-commit
- Commits: Conventional Commits (`feat:`, `fix:`, `chore:`, `test:`)
- Documentar hooks complejos con JSDoc y ejemplos de uso
- No `any`. No `@ts-ignore` sin justificación en comentario.