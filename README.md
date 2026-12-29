# Release Evidence Lab

Projeto de estudo desenvolvido com assistência de IA.

Projeto didático fictício. Não representa experiência profissional nem uma ferramenta em produção. Objetivo: praticar SQL relacional, triagem e reprodução de defeitos, regressão e critérios de homologação.

Python 3.10+ e SQLite, somente biblioteca padrão. Execute em Windows ou Linux:

```sh
python lab.py --db demo.db build v1 exemplo-artifact
python lab.py --db demo.db case v1 total 100
python lab.py --db demo.db run v1 total 99 "fixture de exemplo"
python lab.py --db demo.db defect v1 D1 total blocking "abrir fixture; verificar total"
python lab.py --db demo.db report v1
python lab.py --db demo.db run v1 total 100 "reteste apos correcao ficticia"
python lab.py --db demo.db close v1 D1 2
python lab.py --db demo.db approve v1
python lab.py --db demo.db report v1
python -m unittest -v
```

Use um banco novo para o exemplo (o identificador 2 depende da ordem dos comandos acima). O comando run registra evidência declarada, não executa o software real. O artefato é identificador declarado; não é hash verificado. A decisão é um gate de estudo, não uma autorização real de deploy.

## Arquitetura

- Builds e casos associados por FK composta; não se reutilizam resultados de outra build.
- Execuções append-only pela CLI; consulta CTE retorna última evidência por caso. A divergência esperada/observada é calculada, não informada como PASS.
- Defeito bloqueante exige evidência de reprodução em texto e último reteste aprovado **posterior** ao registro. Falha posterior reabre defeito fechado.
- Sem casos ou com caso ausente/falho ou defeito bloqueante aberto, homologação é recusada. Defeitos menores aparecem no relatório mas não bloqueiam.
- BEGIN IMMEDIATE serializa mutações e a decisão. SQLite local, não serviço distribuído. Build aprovada permanece congelada pela CLI. Não há permissões, assinatura, captura automática de execução, trilha externa inviolável ou garantia contra edição direta do banco.

## Exercícios para implementar antes de apresentar

1. Criar caso de teste que reproduza um defeito envolvendo arredondamento financeiro em centavos (usar inteiros, dados fictícios) e corrigir o código de domínio em uma branch; registrar teste que falha e passa em commits distintos.
2. Calcular SHA-256 real do artefato, impedir aprovação se arquivo mudou e testar alteração concorrente ou versão inexistente. Diferenciar versão declarada de identidade verificada.
3. Estender gate para revisão por pessoa/função separada, aprovando somente a sequência de evidência revisada. Escrever cenário de concorrência envolvendo duas revisões e uma regressão tardia.
4. Usar EXPLAIN QUERY PLAN e massa sintética de 10 mil execuções. Comparar índice composto (build, name, seq) com ausência de índice, métricas e limites; documentar o que o teste não prova para PostgreSQL.
5. Descrever política para defeito menor, risco aceito e teste obrigatório. Não confundir liberação técnica com autorização de produção.

## Revisão de código

Use git init localmente se desejar; confira git status, git diff e os testes antes de cada commit. Não suba arquivo de banco, cache, segredos ou logs reais. Esta base foi preparada com IA; diferencie a base das suas implementações em entrevista.
