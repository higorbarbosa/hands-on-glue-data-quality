# Hands-on | Validação de dados de treinamento com AWS Glue Data Quality, Amazon S3 e AWS Step Functions

[English](README.md) · **DataGuard** · AIP-C01 · Skill 1.3.1

Uma equipe de atendimento pode aproveitar chamados resolvidos para ensinar um assistente a responder às dúvidas mais comuns. Antes de usar essas conversas como exemplos, vale conferir o que de fato veio na exportação.

Imagine que um cliente perguntou onde encontrar a segunda via da fatura. Você abre o CSV, encontra a pergunta e percebe que a resposta está em branco. A exportação terminou com sucesso. Esse arquivo deveria seguir para a equipe que treina o modelo?

Vamos usar o **AWS Glue Data Quality** para avaliar quatro arquivos. No **Step Functions**, você vai acompanhar o caminho de cada arquivo até o destino no S3 e descobrir qual regra determinou cada decisão.

## Conhecendo o DataGuard

O DataGuard é a etapa de revisão entre a equipe de suporte e quem prepara os dados de treinamento. Neste exercício, as equipes combinaram que só vão liberar um lote se ele passar nas sete verificações. Basta um registro com problema para o arquivo inteiro seguir para revisão. O original fica em `incoming/`.

Use o arquivo `valid` como referência. Cada um dos outros arquivos difere dele em **um único campo do registro 42**. Assim fica mais fácil entender o que mudou o resultado. Os chamados são fictícios e as execuções na AWS são reais. Você não precisa treinar um modelo nem enviar dados de clientes.

| Lote | O que mudou no registro 42? | Destino esperado |
|---|---|---|
| `valid` | Nada | `trusted/` |
| `null` | A resposta ficou em branco | `quarantine/` |
| `duplicate` | O ID T042 virou T041 | `quarantine/` |
| `invalid` | A categoria mudou para `other` | `quarantine/` |

## Arquitetura | Uma avaliação por lote

![A primeira linha prepara o catálogo uma vez. A segunda se repete para cada arquivo.](architecture/1-pt.png)

*A primeira linha prepara o catálogo uma vez. A segunda se repete para cada arquivo.*

1. O **S3** guarda os quatro arquivos em pastas separadas.
2. O **crawler do Glue** identifica colunas e partições.
3. O **Data Catalog** descreve a tabela e indica onde estão os dados.
4. Você inicia o **Step Functions** manualmente e informa o nome do lote.
5. A **Lambda** solicita a avaliação e devolve o ID. O fluxo espera 20 segundos entre as consultas.
6. O **Glue Data Quality** lê a partição selecionada. A Lambda consulta os resultados para o fluxo.

<details><summary>Mermaid</summary>

```mermaid
flowchart LR
 subgraph AWS["AWS Cloud • us-east-1"]
  S[(S3 incoming)] --> C[Glue Crawler] --> T[Data Catalog]
  F[Step Functions] --> L[Lambda] --> G[Glue Data Quality]
  T --> G
  G --> L
  L --> Q{Choice}
  Q -->|PASS| A[Lambda • S3 trusted]
  Q -->|FAIL| B[Lambda • S3 quarantine] --> N[SNS]
  Q -->|WAIT| W[20 s] --> L
 end
```

</details>

## Pré-requisitos

- [ ] Entre no [console AWS](https://console.aws.amazon.com/) com um usuário de laboratório e mantenha **US East (N. Virginia)** selecionada. Confira se os nomes abaixo estão livres na conta.
- [ ] Confira o acesso ao CloudShell, S3, Glue, Lambda, SNS, Step Functions e CloudWatch Logs. Um administrador pode preparar os três papéis do passo 2. Confira a permissão `iam:PassRole` e eventuais restrições do Lake Formation. Consulte as [permissões do Glue](https://docs.aws.amazon.com/glue/latest/dg/data-quality-authorization.html).
- [ ] Reserve **45 a 75 minutos**. Use o terminal do navegador para os scripts e o console visual para o bucket, o crawler, a primeira execução e a conferência dos resultados. O CloudShell já inclui a AWS CLI e mantém arquivos na sua pasta pessoal. Você não precisa instalar nada no computador, criar chaves de acesso ou usar CloudFormation.

**Custo.** Estimativa de US$ 0,20 a US$ 1 em us-east-1 para este exemplo em 30 de dezembro de 2026. A maior parte vem do crawler e das quatro avaliações com dois workers. Elas duraram 138, 138, 92 e 153 segundos. Repetir os testes aumenta o consumo. O armazenamento de dados e logs pode gerar custos até a limpeza. Consulte os [preços do Glue](https://aws.amazon.com/glue/pricing/).

## Conhecendo a estrutura do projeto

📂 `hands-on-glue-data-quality/`
- 📁 `data/incoming/tickets/` — quatro exemplos, um por partição.
- 📄 [rules.dqdl](code/rules.dqdl) e [schema.py](code/schema.py) — as regras e o ajuste das colunas do CSV.
- 📄 [workflow.json](code/workflow.json) e [lambda_function.py](code/lambda_function.py) — o fluxo de decisão e as chamadas aos serviços.
- 📄 [deploy.sh](code/deploy.sh) — cria um componente por vez. O [inspect_batches.py](code/inspect_batches.py) consulta os resultados.

☁️ Comece pelo bucket privado. O clone apenas baixa os arquivos. O processamento pago começa quando você executa o crawler e, depois, o fluxo.

## O que você vai criar?

| Serviço | Nome | Para que serve |
|---|---|---|
| Amazon S3 | `dataguard-…` | Originais e cópias separadas por destino. |
| IAM | `DataGuardGlue` | Autoriza o crawler e o avaliador a ler a entrada. |
| IAM | `DataGuardLambda` | Permite avaliar, copiar e publicar avisos. |
| IAM | `DataGuardFlow` | Autoriza o Step Functions a invocar a função. |
| Glue Data Catalog | `dataguard.tickets` | Banco e tabela com quatro partições. |
| Glue crawler / Data Quality | `DataGuard` | O crawler descobre o esquema. O conjunto de regras avalia os registros. |
| AWS Lambda | `DataGuard` | Uma função Python executa tarefas diferentes conforme a ação recebida. |
| Step Functions | `DataGuard` | Máquina de estados Standard que espera e escolhe o caminho. |
| Amazon SNS | `DataGuard` | Tópico Standard para avisos de rejeição. |
| CloudWatch Logs | `/aws/lambda/DataGuard`, `/aws-glue/…` | Diagnóstico das execuções. Os grupos do Glue podem ser compartilhados. |

## Passo a passo

### 1. Prepare um bucket privado

Abra **S3 → Buckets → Create bucket**. Escolha **General purpose** e **Global namespace**. Defina um nome exclusivo em minúsculas começando por `dataguard-`. Use seu próprio sufixo em todas as etapas.

![Comece na Virgínia do Norte com um bucket de uso geral.](images/infra-console-01.png)

*Comece na Virgínia do Norte com um bucket de uso geral.*

Mantenha as ACLs desativadas e a opção **Block all public access** marcada. Neste bucket descartável, deixe o versionamento desativado para a limpeza não deixar versões anteriores.

![Os arquivos só precisam de acesso autenticado.](images/infra-console-02.png)

*Os arquivos só precisam de acesso autenticado.*

Mantenha **SSE-S3** e clique em **Create bucket**. Em **Properties → Default encryption**, confira se as chaves são gerenciadas pelo S3. Na nossa execução faltou permissão para reaplicar a criptografia pelo assistente. Confirmamos o SSE-S3 antes de enviar os arquivos.

### 2. Abra o CloudShell e confira o projeto

Clique no ícone de terminal do console e aguarde o prompt. Troque o nome do bucket e execute os comandos na mesma aba.

```bash
export AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""
export B=dataguard-your-unique-suffix
aws --version
python3 -c 'import boto3; print(boto3.__version__)'
git clone --depth 1 https://github.com/higorbarbosa/hands-on-glue-data-quality.git
cd hands-on-glue-data-quality
ls code
find data -name '*.csv'
```

![Confira os quatro caminhos dos CSVs antes de alterar o catálogo.](images/infra-console-03.png)

*Confira os quatro caminhos dos CSVs antes de alterar o catálogo.*

Execute o teste local. Você deve ver `[]`, `[4]`, `[5]` e `[6]`. Essas são as falhas previstas. Ainda vamos consultar o Glue.

```bash
python3 code/check.py
```

**Preparação do IAM.** Se os papéis já existirem, peça ao responsável para conferir as relações de confiança e o ARN do bucket. Caso contrário, um administrador autorizado deve revisar o [roles.py](code/roles.py) e executar o próximo comando uma vez no próprio CloudShell com o mesmo projeto, região e valor de `B`. O script cria três papéis com uma política inline em cada um. Se o nome já existir, ele para.

```bash
python3 code/roles.py
```

### 3. Separe os lotes por pasta

Volte à sessão de laboratório. Confira `echo "$B"`. Envie apenas as entradas e crie o banco que vai guardar a definição da tabela.

```bash
aws s3 cp data/incoming/ "s3://$B/incoming/" --recursive
aws s3 ls "s3://$B/" --recursive
aws glue create-database --database-input '{"Name":"dataguard"}'
```

![Na aba Objects do bucket, localize incoming/.](images/infra-console-04.png)

*Na aba Objects do bucket, localize incoming/.*

Abra **incoming/ → tickets/**. O texto antes do sinal de igual vira a chave da partição. O valor depois dele identifica o lote.

![As quatro pastas usam o mesmo esquema.](images/infra-console-05.png)

*As quatro pastas usam o mesmo esquema.*

Abra **batch=valid/**. Mantenha exatamente um CSV por partição. A função avalia a partição e copia o arquivo com o nome esperado.

![Com um arquivo por partição, fica claro qual lote foi avaliado.](images/infra-console-06.png)

*Com um arquivo por partição, fica claro qual lote foi avaliado.*


### 4. Descubra a tabela pelo console do Glue

Acesse **AWS Glue → Data Catalog → Crawlers/Classifiers → Create crawler**. Digite `DataGuard` e clique em **Next**.

![O nome identifica o crawler no histórico de execuções.](images/infra-create-07.png)

*O nome identifica o crawler no histórico de execuções.*

Na pergunta sobre tabelas existentes, mantenha **Not yet**. Já temos banco e arquivos, mas ainda falta descobrir a tabela. Clique em **Add a data source**.

![A origem é uma pasta do S3.](images/infra-create-08.png)

*A origem é uma pasta do S3.*

Escolha **S3 → In this account**. Preencha `s3://SEU-BUCKET/incoming/tickets/` com seu bucket. Mantenha **Crawl all sub-folders**. O console mostrou um aviso ao listar conexões. A leitura direta do S3 neste lab dispensa conexão personalizada. Se o próprio S3 estiver inacessível, confira o caminho e o papel IAM.

![O caminho termina um nível acima das quatro pastas dos lotes.](images/infra-create-09.png)

*O caminho termina um nível acima das quatro pastas dos lotes.*

Clique em **Add an S3 data source**. Se escolheu a raiz do bucket, corrija agora. Uma nova varredura da raiz poderia incluir os arquivos rejeitados.

![Confira se a origem termina em incoming/tickets/.](images/infra-create-10.png)

*Confira se a origem termina em incoming/tickets/.*

Clique em **Next → Use another role → DataGuardGlue**. Neste ambiente com acesso via IAM, deixe desmarcada a opção de credenciais do Lake Formation. Se o catálogo for governado pelo Lake Formation, solicite as permissões ao administrador.

![Reutilize o papel do Glue preparado no passo 2.](images/infra-create-11.png)

*Reutilize o papel do Glue preparado no passo 2.*

Avance. Em **Target database**, selecione `dataguard`. Deixe o prefixo de tabela em branco para usar o nome da pasta. Selecione **On demand**.

![On demand evita execuções agendadas.](images/infra-create-12.png)

*On demand evita execuções agendadas.*

Clique em **Next** e compare a origem, o papel e o banco com os valores escolhidos.

![Revise os valores antes de criar o crawler.](images/infra-create-13.png)

*Revise os valores antes de criar o crawler.*

Clique em **Create crawler**. Quando a página de detalhes abrir, clique uma vez em **Run crawler**. Aqui começa o processamento cobrado.

![Criar o crawler e executá-lo são ações separadas.](images/infra-create-14.png)

*Criar o crawler e executá-lo são ações separadas.*

Atualize **Crawler runs** até aparecer **Completed**. Abra o link na coluna **Table changes**. Se houver várias tabelas, confira o caminho e os cabeçalhos dos CSVs antes de avançar.

![Em 37 segundos, o crawler descobriu a tabela tickets e quatro partições.](images/infra-create-15.png)

*Em 37 segundos, o crawler descobriu a tabela tickets e quatro partições.*

### 5. Confira o que o Glue reconheceu

De volta ao CloudShell, compare as duas primeiras linhas do CSV com os nomes das colunas. Se abriu outro terminal, volte a `~/hands-on-glue-data-quality` e exporte novamente `B` e a região.

```bash
head -2 data/incoming/tickets/batch=valid/dataset-valid.csv
aws glue get-table --database-name dataguard --name tickets \
  --query 'Table.[StorageDescriptor.Columns[].Name,PartitionKeys[].Name]'
```

![O crawler inferiu col0 a col3 e reconheceu batch corretamente.](images/infra-create-16.png)

*O crawler inferiu col0 a col3 e reconheceu batch corretamente.*

Uma regra sobre `answer` precisa de uma coluna com esse nome. Execute [schema.py](code/schema.py). Ele confere o endereço, a chave de partição e a sequência de colunas esperada, define quatro campos de texto e configura a leitura para pular uma linha de cabeçalho. Os CSVs permanecem intactos. Repita a consulta anterior.

```bash
python3 code/schema.py
```

![Confira ticket_id, category, question, answer e a chave de partição batch.](images/infra-verify-24.png)

*Confira ticket_id, category, question, answer e a chave de partição batch.*

Leia [rules.dqdl](code/rules.dqdl) antes de criar o conjunto de regras. Por que testar completude e comprimento? Uma string vazia em CSV pode passar em [IsComplete](https://docs.aws.amazon.com/glue/latest/dg/dqdl-rule-types-IsComplete.html). Exigir comprimento maior que zero também captura o texto vazio. Uma resposta só com espaços exigiria outra validação.

```bash
cat code/rules.dqdl
bash code/deploy.sh rules
aws glue get-data-quality-ruleset --name DataGuard --query Ruleset --output text
```

![As sete regras verificam perguntas, respostas, IDs, categorias e tamanho do lote.](images/infra-verify-25.png)

*As sete regras verificam perguntas, respostas, IDs, categorias e tamanho do lote.*

### 6. Conecte o avaliador ao fluxo

Os próximos comandos usam a AWS CLI no console. Leia [deploy.sh](code/deploy.sh) antes de executar uma linha por vez. Pare se alguma falhar. Primeiro crie o destino dos avisos.

```bash
bash code/deploy.sh topic
```

Abra **Amazon SNS → Topics → DataGuard → Subscriptions**. Deixe a lista vazia. O ID da mensagem permite confirmar que o SNS aceitou a publicação. Sem assinaturas, ninguém recebe e-mail.

![O laboratório verifica a publicação sem cadastrar um endereço de e-mail.](images/infra-console-36.png)

*O laboratório verifica a publicação sem cadastrar um endereço de e-mail.*

Agora crie a função e a máquina de estados. O script empacota o Python em `handler.zip` e preenche o número da conta em uma cópia local do fluxo. Mantenha `local.json` privado.

```bash
bash code/deploy.sh function
bash code/deploy.sh flow
```

![A função começa em Pending. O script aguarda até que fique ativa.](images/infra-create-17.png)

*A função começa em Pending. O script aguarda até que fique ativa.*

Abra **Lambda → Functions → DataGuard → Configuration → Environment variables**. Confira se `BUCKET` aponta para seu bucket. Em **Code**, localize `pushDownPredicate`. Para o lote `valid`, a condição `batch='valid'` deixa os outros 300 registros fora da avaliação.

![BUCKET contém o nome sem o prefixo s3://.](images/infra-verify-18.png)

*BUCKET contém o nome sem o prefixo s3://.*

Em **Step Functions → State machines**, abra `DataGuard`. O fluxo é do tipo **Standard**. Enquanto o Glue trabalha, o estado de espera evita manter a Lambda em execução.

![Confira se a máquina está Active.](images/infra-verify-19.png)

*Confira se a máquina está Active.*

![A decisão vale para o arquivo inteiro. Um erro técnico interrompe a execução.](architecture/2-pt.png)

*A decisão vale para o arquivo inteiro. Um erro técnico interrompe a execução.*

1. O **Glue** avalia a partição com as sete regras.
2. A **Lambda** diferencia um job em andamento de uma avaliação concluída.
3. O **Choice** lê `$.report.status`. Se receber `WAIT`, volta ao temporizador.
4. Se todas passarem, a Lambda copia o CSV para `trusted/`.
5. Se uma regra falhar, uma cópia segue para `quarantine/`.
6. Só esse segundo caminho publica no **SNS**. Se o job do Glue falhar ou a avaliação estiver incompleta, a função gera um erro antes da cópia.

### 7. Comece pelo arquivo de referência

Clique em **Start execution**. Digite `valid` em **Name** e substitua a entrada de exemplo pelo JSON abaixo. O nome ajuda a localizar a execução. É o conteúdo da entrada que seleciona os dados.

```json
{"batch":"valid"}
```

![Confira os dois campos antes de iniciar a avaliação paga.](images/infra-verify-21.png)

*Confira os dois campos antes de iniciar a avaliação paga.*

Clique uma vez em **Start execution**. Em **Graph view**, acompanhe **Evaluate → Wait for Glue → Read results**. É normal rever os mesmos estados. O fluxo consulta o mesmo ID de execução do Glue.

![A espera impede consultas contínuas ao Glue.](images/infra-verify-20.png)

*A espera impede consultas contínuas ao Glue.*

Selecione **Execution input and output**. Procure `status: trusted`, a lista `failed` vazia e a chave `trusted/dataset-valid.csv`. A primeira execução terminou em 2 minutos e 23 segundos.

![O lote de referência seguiu pelo caminho de aprovação.](images/infra-verify-22.png)

*O lote de referência seguiu pelo caminho de aprovação.*

Para ver as regras, selecione **Evaluate** no grafo da execução e copie `run` da saída da etapa. Substitua o valor de exemplo abaixo. A consulta lê um resultado já existente.

```bash
RUN=dqrun-REPLACE_ME
RESULT=$(aws glue get-data-quality-ruleset-evaluation-run --run-id "$RUN" --query 'ResultIds[0]' --output text)
aws glue get-data-quality-result --result-id "$RESULT" \
  --query 'RuleResults[].[Name,Result,EvaluatedRule]' --output table
```

![Todas as regras retornaram PASS na partição de controle.](images/infra-verify-26.png)

*Todas as regras retornaram PASS na partição de controle.*


### 8. Introduza um problema por vez

Volte a **State machines → DataGuard → Start execution** e repita o passo anterior uma vez por linha. Mantenha os nomes em minúsculas para o script localizar as execuções. Use aspas em `"null"` porque esse é o nome da pasta.

| Name | Input | O que observar |
|---|---|---|
| `null` | `{"batch":"null"}` | Qual regra detecta a resposta vazia? |
| `duplicate` | `{"batch":"duplicate"}` | Quantos IDs continuam únicos? |
| `invalid` | `{"batch":"invalid"}` | O que acontece com uma categoria desconhecida? |

Na nossa execução, usamos [run.sh](code/run.sh) no CloudShell para iniciar os três casos em sequência rápida. Se já usou os botões acima, **pule este bloco**. Se a conta limitar avaliações simultâneas, espere uma terminar antes de iniciar a próxima.

```bash
for batch in null duplicate invalid; do bash code/run.sh "$batch"; done
```

![A referência já havia terminado enquanto os três testes ainda estavam em andamento.](images/infra-verify-23.png)

*A referência já havia terminado enquanto os três testes ainda estavam em andamento.*

Atualize **Executions**. Quatro resultados verdes podem surpreender. **Succeeded** significa que o Step Functions concluiu a tarefa. Encaminhar corretamente um lote ruim para a quarentena também é um sucesso.

![Os quatro fluxos terminaram com sucesso, mas só um arquivo foi aprovado.](images/infra-verify-28.png)

*Os quatro fluxos terminaram com sucesso, mas só um arquivo foi aprovado.*

Abra **null → Execution input and output**. O leitor de CSV devolveu uma string vazia. A regra `IsComplete` passou e `ColumnLength "answer" > 0` falhou.

![A Rule_4 identificou uma resposta com zero caracteres.](images/infra-verify-29.png)

*A Rule_4 identificou uma resposta com zero caracteres.*

Desça até **Events**. Acompanhe a última transição do Choice até **Quarantine and notify**. Se o fluxo em si falhar, investigue a primeira tarefa com erro antes de confiar na saída.

![Use o histórico de execução para reconstruir o caminho percorrido.](images/infra-verify-30.png)

*Use o histórico de execução para reconstruir o caminho percorrido.*

Abra **duplicate**. O registro 42 agora usa T041. Os registros 41 e 42 ficaram com o mesmo identificador. Sobram **98 linhas com IDs únicos em 100**, embora tenhamos alterado um único valor.

![A Rule_5 rejeitou o lote com ID repetido.](images/infra-verify-31.png)

*A Rule_5 rejeitou o lote com ID repetido.*

Abra **invalid**. A categoria `other` está fora da lista aceita. A equipe exige que todas as linhas estejam corretas. Por isso, mesmo com 99% de conformidade, o lote segue para revisão.

![A Rule_6 detectou a categoria fora da lista permitida.](images/infra-verify-32.png)

*A Rule_6 detectou a categoria fora da lista permitida.*

### 9. Confira as evidências no S3 e no Glue

Execute o relatório de leitura na pasta do projeto. Ele relaciona cada execução à avaliação do Glue. Confira se aparecem **100 linhas por execução**. Uma contagem de 400 indicaria que a avaliação incluiu outros lotes.

```bash
python3 code/inspect_batches.py
```

![Um arquivo passou nas sete regras. Os outros falharam em regras distintas, cada um com um ID de publicação no SNS.](images/infra-verify-27.png)

*Um arquivo passou nas sete regras. Os outros falharam em regras distintas, cada um com um ID de publicação no SNS.*

| Lote | Regras aprovadas | Métrica observada | Tempo do Glue |
|---|---|---|---|
| valid | 7/7 | RowCount = 100 | 138 s |
| null | 6/7 | MinimumLength = 0 | 138 s |
| duplicate | 6/7 | Uniqueness = 0.98 | 92 s |
| invalid | 6/7 | Compliance = 0.99 | 153 s |

Abra o bucket no S3. Cada prefixo aparece quando o primeiro objeto é gravado ali. Por isso você não precisou criar as pastas de destino manualmente.

![A origem e os dois destinos aparecem no mesmo bucket.](images/infra-verify-33.png)

*A origem e os dois destinos aparecem no mesmo bucket.*

Abra **trusted/**. No exemplo, esse é o único prefixo que um processo de treinamento deveria consultar.

![Apenas dataset-valid.csv foi aprovado.](images/infra-verify-34.png)

*Apenas dataset-valid.csv foi aprovado.*

Abra **quarantine/**. Agora você consegue dizer à equipe de suporte qual campo corrigir em cada arquivo. Para uma nova revisão, preserve o original e use uma nova versão. Este laboratório aceita apenas os quatro nomes de lote fornecidos.

![Os três arquivos rejeitados ficam separados dos dados aprovados.](images/infra-verify-35.png)

*Os três arquivos rejeitados ficam separados dos dados aprovados.*

## Como esses dados chegariam ao treinamento?

![Proposta para produção. Os serviços adicionais não foram implantados neste exercício.](architecture/3-pt.png)

*Proposta para produção. Os serviços adicionais não foram implantados neste exercício.*

1. Grave um lote imutável no S3 com uma chave exclusiva e registre a versão.
2. Use o EventBridge para detectar apenas entradas concluídas. Ignore as saídas para evitar que o fluxo se acione novamente.
3. Adapte o DataGuard para registrar novas partições, evitar eventos repetidos e conferir a versão da origem antes da cópia.
4. Limite o acesso do treinamento aos objetos aprovados. Acrescente verificações de privacidade, distribuição de classes e conteúdo antes da liberação.
5. Use o SageMaker Pipelines para avaliação e treinamento.
6. Revise o modelo no Model Registry. A qualidade da entrada e a aprovação do modelo respondem a perguntas diferentes.

## 10. Limpe o ambiente

Confira se as quatro execuções terminaram e o crawler está parado. Verifique os nomes abaixo. Se algum recurso pertencer a outro projeto, pare. Excluir um banco pode remover outras tabelas dele.

```bash
echo "$B"
aws s3 ls "s3://$B/" --recursive
aws glue get-tables --database-name dataguard --query 'TableList[].Name'
```

![Espere quatro originais, quatro cópias e somente a tabela tickets.](images/infra-cleanup-37.png)

*Espere quatro originais, quatro cópias e somente a tabela tickets.*

Leia [cleanup.sh](code/cleanup.sh). Substitua o exemplo pelo mesmo nome de bucket. O script solicita a exclusão da máquina de estados e remove Lambda e seus logs, SNS, regras, crawler, tabela e banco. Depois limpa as chaves dos exemplos e remove o bucket vazio.

```bash
bash code/cleanup.sh dataguard-your-unique-suffix
```

![O bucket pode ser excluído quando os objetos do lab tiverem sido removidos.](images/infra-cleanup-38.png)

*O bucket pode ser excluído quando os objetos do lab tiverem sido removidos.*

Se a limpeza parar em `DeleteDatabase`, confira as permissões do Glue sobre catálogo, banco, tabelas e `userDefinedFunction/dataguard/*`. Precisamos corrigir essa permissão e concluir os comandos restantes separadamente. Confira o inventário antes de retomar.

Atualize os consoles e execute [inventory.py](code/inventory.py). A exclusão do Step Functions pode levar alguns minutos. Eventos históricos e métricas podem permanecer depois da remoção dos recursos.

```bash
python3 code/inventory.py
```

![Nosso inventário final retornou zero para os sete tipos de recurso.](images/infra-cleanup-39.png)

*Nosso inventário final retornou zero para os sete tipos de recurso.*

Em **CloudWatch → Log groups**, confira `/aws-glue/crawlers` e `/aws-glue/data-quality/`. Remova somente os fluxos do seu crawler e dos seus IDs de execução. Exclua o grupo inteiro apenas se foi criado para este lab e se nenhum outro projeto o utiliza.

**Papéis IAM reutilizáveis.** Mantenha os papéis se forem compartilhados ou reservados para outros labs. Revise o ARN do bucket antes de reutilizá-los. Somente em um ambiente descartável, abra **IAM → Roles**, selecione cada papel exclusivo da tabela de recursos e confirme em **Delete**. Remova a cópia local do CloudShell depois de salvar eventuais alterações pessoais.

## Solução de problemas

- **AccessDenied.** Confira a identidade e a ação na mensagem. O usuário do console, o Glue, a Lambda e o Step Functions usam permissões diferentes. Depois de alterar o IAM, aguarde a propagação.
- **ExecutionAlreadyExists.** O fluxo Standard não permite reutilizar imediatamente o nome de uma execução. Consulte a existente. Usar outro nome exige ajustar o relatório e iniciar uma nova avaliação paga.
- **Resultado inesperado.** Confira as quatro partições, o cabeçalho e os caminhos antes de repetir o teste. Se o job estiver em `FAILED`, consulte os logs do Glue. Uma falha técnica nunca deve liberar um arquivo.

## Dicas para o exame · AIP-C01

- O crawler descobre a estrutura. O DQDL define os critérios de qualidade. O estado Choice aplica a decisão.
- A quarentena guarda dados para investigação. Uma fila de mensagens não entregues (DLQ) recebe mensagens que o consumidor não conseguiu processar.

## Resumo e conclusão

À primeira vista, a exportação parecia correta. Cada arquivo tinha 100 registros. Ainda assim, faltava uma resposta, um ID aparecia duas vezes e uma categoria estava fora da lista. Conferir apenas a quantidade de linhas teria liberado os quatro arquivos.

Com o DataGuard, a equipe sabe o que corrigir em cada lote rejeitado. Resta entender se as respostas aprovadas são úteis, corretas e representativas. As sete verificações de estrutura não respondem a essa pergunta. O próximo passo é revisar o conteúdo e montar um conjunto de avaliação representativo.

