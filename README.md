# Sistema de gestão de processos

Aplicação web para criar, consultar e acompanhar processos organizados por setores e mesas. O backend usa FastAPI e SQLite; a interface é feita com HTML, CSS e JavaScript em módulos.

## Funcionalidades atuais

### Início e listas

- A lista **Processos da mesa** mostra apenas processos cuja mesa atual é a mesa selecionada.
- Filtros por número ou assunto, status e marcadores da mesa. Na lista da mesa, é possível selecionar processos e adicionar ou remover marcadores em lote.
- Os modos **Processos disponibilizados** e **Concluídos** mostram suas próprias contagens. Os indicadores do painel acompanham a lista selecionada e ficam ocultos em **Concluídos**.
- A busca geral encontra processos visíveis ao usuário, inclusive de outras mesas. Acesso exclusivo também aparece em **Processos disponibilizados**, sem incluir o processo na lista da mesa do usuário convidado.

### Processos, visibilidade e acesso

- Um processo novo começa com status **Em andamento** e recebe um número no formato `PROC-000001`.
- Níveis de acesso: **Público** (visível entre setores e mesas), **Restrito** (setor de criação e mesa responsável atual) e **Privado** (mesa responsável atual). A visibilidade também considera os acessos exclusivos concedidos.
- Usuários de fora da mesa, sem acesso exclusivo, podem consultar e baixar arquivos, mas não alterar nem excluir o processo ou seus documentos.
- **Acesso exclusivo** concede edição a um usuário ativo pesquisado por nome ou e-mail, inclusive de outro setor. A pessoa não ganha o processo na lista da própria mesa. Ela não pode administrar outros acessos exclusivos, marcadores ou privacidade.
- **Tramitar** transfere o processo para uma mesa do mesmo setor ou de outro setor. O histórico acompanha o processo; os marcadores pertencem à mesa e não são levados para uma mesa diferente. Os blocos de assinatura disponíveis correspondem à mesa atual do processo.
- A alteração de status, privacidade, acesso exclusivo, tramitação e outras ações do processo são registradas no andamento, conforme a operação. Comentários ficam separados do andamento.

### Status e ciclo do processo

- Status selecionáveis: **Em análise**, **Em andamento** e **Aguardando solicitação**.
- Ao tramitar para outra mesa, o status passa para **Tramitado**.
- Ao incluir documentos em um bloco de assinatura, o processo pode passar para **Aguardando assinatura**; após a assinatura, passa para **Assinado** quando não houver documentos pendentes no bloco.
- **Sobrestado** pausa o processo até a data e hora definidas e depois restaura o status anterior. Usuários da mesa atual podem remover o sobrestamento.
- **Concluído** bloqueia alterações comuns. Permanecem disponíveis consulta, acesso a relações, criação de vínculos e alteração de privacidade conforme as permissões da tela.

### Marcadores, comentários e relações

- Marcadores são etiquetas com ícone e cor, vinculadas à mesa. Cada mesa pode ter seu próprio conjunto. O histórico dos marcadores fica em **Painel de controle > Marcadores**.
- Comentários são privados à mesa em que foram escritos e não aparecem no andamento. Depois de uma tramitação, usuários da mesa de destino também podem incluir comentários para aquela mesa.
- **Vincular** anexa a um processo principal outro processo da mesma mesa. O processo vinculado sai da lista principal da mesa; é possível desvinculá-lo. Tramitar o processo vinculado encerra automaticamente o vínculo.
- **Relacionar** cria um novo processo normal na mesa atual e mantém a referência entre os dois processos, com links para abrir cada um.

### Documentos e assinatura

- É possível anexar arquivos de até 20 MB, informar o título exibido no processo, baixar e pré-visualizar arquivos compatíveis. Arquivos são armazenados em `uploads/documentos/`.
- A prévia atende PDF, imagens, planilhas `.xlsx`, `.xlsm`, `.ods` e `.csv`, apresentações `.pptx`, documentos `.docx`, texto e arquivos `.zip`. Alguns formatos têm limites de linhas, colunas ou caracteres; os demais podem ser baixados.
- O editor **Novo** cria documentos formatados e gera um PDF anexado ao processo. Os modelos de **Despacho** e **Termo de encerramento** incluem o número do processo.
- Blocos de assinatura pertencem à mesa atual do processo. O gerente responsável pelo bloco assina os documentos; após a assinatura, o documento sai do bloco. O sistema guarda dados de assinatura e código para verificação.
- Documentos editoriais e PDFs ficam em `uploads/documentos_editoriais/`.

### Administração e preferências

- Perfis: funcionário (`1`), administrador (`2`) e gerente (`3`). O administrador pode criar setores e cadastrar funcionários ou gerentes. Todos os perfis podem criar mesas para seu setor.
- E-mails de funcionários e gerentes devem terminar em `@empresa.sp.gov.br`; e-mails administrativos devem terminar em `@admin.sp.gov.br`.
- No primeiro login, o sistema recomenda a troca da senha e oferece atalho para o perfil. A nova senha exige no mínimo 12 caracteres, uma letra maiúscula, um número e um caractere especial; a troca também fica disponível no perfil.
- A criação de setores e usuários registra auditoria administrativa. A interface também oferece perfil, tema e tamanho de fonte.

## Requisitos e inicialização

Execute os comandos na pasta raiz do projeto. No PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python repository.py
python repositories/add_admin.py (caso não tenha criado o administrador)
uvicorn main:app --reload
```

`repository.py` executa as migrações pendentes e prepara o esquema inicial. `repositories/add_admin.py` solicita os dados do primeiro setor e administrador; o e-mail deve usar `@admin.sp.gov.br` e a senha 12345. Depois de entrar no sistema, crie a primeira mesa pela opção de criar mesa.

Ao iniciar o servidor, `migrations.py` aplica as atualizações de esquema pendentes e registra as versões em `schema_migrations`. O banco `banco.db` é SQLite e o servidor deve ser iniciado a partir da raiz do projeto.

- Sistema: `http://127.0.0.1:8000`
- Documentação interativa da API: `http://127.0.0.1:8000/docs`

### Limpar os dados

`repository_alteracoes.py` apaga os registros de todas as tabelas, inclusive usuários, setores, mesas e o registro de versão das migrações; mantém a estrutura das tabelas e não recria um administrador. Use somente se quiser reiniciar os dados. Depois, inicie o servidor para reaplicar as migrações e execute `python repositories/add_admin.py` para cadastrar o administrador novamente.

A limpeza do banco não apaga arquivos já gravados nas pastas `uploads/`. Arquivos que ficarem sem registro no banco podem ser removidos manualmente, se desejar.

## Organização do código

- `main.py`: configuração do FastAPI, rotas, migrações no início e monitoramento de sobrestamentos vencidos.
- `database.py` e `migrations.py`: conexões SQLite e controle de versões do esquema.
- `repository.py` inicializa o banco executando as migrações; `schema.py` define o esquema inicial e `repositories/add_admin.py` cadastra o primeiro administrador.
- O [diagrama ER do banco](docs/diagrama-banco.md) mostra as tabelas e relações do esquema atual.
- `routes/`: endpoints HTTP e validação das requisições. `processos_common.py` reúne utilitários compartilhados e `processos_preview.py` atende prévias de anexos.
- `services/`: regras de aplicação, autenticação, arquivos, documentos editoriais e geração de PDF.
- `repositories/`: consultas e gravações no SQLite. `processos_documentos_repository.py` concentra anexos e documentos editoriais.
- `domain/process_status.py`: valores de status usados no backend. A interface mantém os rótulos correspondentes em `protocolo-digital/js/process-status.js`.
- `protocolo-digital/`: interface HTML, CSS e JavaScript. `uploads/`: arquivos enviados e PDFs gerados.

Para uma alteração no esquema, adicione uma nova versão incremental em `migrations.py`; mantenha `repositories/` focada em consultas e gravações, sem criação de tabelas.

## Rotas principais

| Grupo | Rotas principais |
| --- | --- |
| Sessão | `POST /login`, `GET /sessao`, `POST /logout`, `POST /senha` |
| Mesas e processos | `GET /minhas-mesas`, `POST /mesa-atual`, `POST /cadastrarMesa`, `POST /processos`, `GET /mesas/{mesa_id}/processos`, `GET /mesas/{mesa_id}/processos/concluidos` |
| Busca e consulta | `GET /processos/busca`, `GET /processos/disponibilizados`, `GET /processos/{processo_id}` |
| Status e ciclo | `PATCH /processos/{processo_id}/situacao`, `PATCH /processos/{processo_id}/nivel-acesso`, `POST /processos/{processo_id}/tramitacoes`, `POST/DELETE /processos/{processo_id}/sobrestamento`, `POST /processos/{processo_id}/concluir` |
| Relações e comentários | `GET /processos/{processo_id}/anexaveis`, `POST /processos/{processo_id}/anexados`, `DELETE /processos/{processo_id}/vinculo`, `POST /processos/{processo_id}/relacionados`, `GET/POST /processos/{processo_id}/comentarios` |
| Marcadores | `/marcadores`, `/marcadores/processos`, `/marcadores/historico`, `/processos/{processo_id}/marcadores` |
| Documentos | `/processos/{processo_id}/documentos`, `/documentos/{documento_id}/preview`, `/documentos/{documento_id}/download`, `/processos/{processo_id}/documentos-editoriais`, `/documentos-editoriais/{documento_id}` |
| Assinaturas | `/blocos-assinatura`, `/processos/{processo_id}/blocos-assinatura`, `/blocos-assinatura/{block_id}/documentos/assinar`, `/assinaturas/verificar` |
| Administração | `/setores`, `/cadastrarsetor`, `/setores/historico`, `/cadastrarfuncionario`, `/usuarios/historico` |

Consulte `/docs` para métodos, parâmetros e respostas detalhados.
