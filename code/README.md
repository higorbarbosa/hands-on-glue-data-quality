# DataGuard · AWS CloudShell

[English walkthrough](../README.md) · [Guia em português](../README.pt-BR.md)

Run from the repository root in an isolated sandbox in `us-east-1`. Export `B` with your bucket name. Use the console for the bucket, crawler and first execution. The scripts assume the names in the guide.

Execute na raiz do repositório em um ambiente de testes isolado em `us-east-1`. Exporte o nome do bucket na variável `B`. Crie o bucket e o crawler pelo console e inicie a primeira execução por lá. Use os nomes do guia.

| File / Arquivo | English | Português |
|---|---|---|
| check.py | Check the four local samples | Confira os quatro lotes locais |
| roles.py | Administrator only, creates three service roles | O administrador cria três papéis de serviço |
| schema.py | Map CSV headers after the crawl | Ajuste os nomes das colunas após o crawler |
| deploy.sh | Create one component per command | Crie um componente por comando |
| run.sh | Start a test batch | Inicie um lote de teste |
| inspect_batches.py | Compare Glue results | Compare os resultados do Glue |
| cleanup.sh | Delete lab resources, keeping IAM | Remova os recursos do lab e mantenha o IAM |
| inventory.py | Count seven resource types | Confira sete tipos de recurso |

**IAM** · Scope `iam:PassRole` to the lab roles. Execution details may require `states:DescribeStateMachineForExecution`. For `glue:DeleteDatabase`, include the catalog, database, tables and `userDefinedFunction/dataguard/*`.

Restrinja `iam:PassRole` aos papéis do lab. A visualização da execução pode exigir `states:DescribeStateMachineForExecution`. Para `glue:DeleteDatabase`, inclua catálogo, banco, tabelas e `userDefinedFunction/dataguard/*`.
