# Diagrama do banco de dados

Diagrama ER do esquema SQLite atual, conforme `schema.py` e as migrações. As colunas `PK`, `FK` e `UK` indicam chave primária, estrangeira e restrição única.

```mermaid
erDiagram
    SCHEMA_MIGRATIONS {
        INTEGER version PK
        TEXT applied_at
    }

    SETORES {
        INTEGER id PK
        TEXT nome UK
        TEXT descricao
        INTEGER ativo
    }

    MESAS {
        INTEGER id PK
        TEXT nome
        INTEGER setor_id FK
        INTEGER ativa
    }

    USUARIOS {
        INTEGER id PK
        TEXT nome
        TEXT email UK
        TEXT senha
        INTEGER nivel_acesso
        INTEGER setor_id FK
        INTEGER ativo
        TEXT primeiro_login_em
    }

    PROCESSOS {
        INTEGER id PK
        TEXT numero UK
        TEXT assunto
        TEXT situacao
        TEXT nivel_acesso
        INTEGER setor_responsavel_id FK
        INTEGER setor_criacao_id FK
        INTEGER mesa_atual_id FK
        INTEGER criado_por_id FK
        INTEGER responsavel_id FK
        INTEGER sobrestado_por_id FK
        TEXT sobrestado_ate
        TEXT criado_em
        TEXT atualizado_em
    }

    DOCUMENTOS {
        INTEGER id PK
        INTEGER processo_id FK
        TEXT nome
        TEXT caminho_arquivo
        INTEGER enviado_por_id FK
        TEXT criado_em
    }

    DOCUMENTOS_EDITORIAIS {
        INTEGER id PK
        INTEGER processo_id FK
        TEXT nome
        TEXT conteudo_html
        INTEGER criado_por_id FK
        INTEGER atualizado_por_id FK
        INTEGER pdf_documento_id FK
        TEXT tipo_documento
    }

    HISTORICO {
        INTEGER id PK
        INTEGER processo_id FK
        INTEGER usuario_id FK
        TEXT acao
        TEXT descricao
        TEXT criado_em
    }

    PROCESSO_HISTORICO {
        INTEGER id PK
        INTEGER processo_id FK
        INTEGER usuario_id FK
        TEXT acao
        TEXT descricao
        TEXT criado_em
    }

    PROCESSO_COMENTARIOS {
        INTEGER id PK
        INTEGER processo_id FK
        INTEGER mesa_id FK
        INTEGER usuario_id FK
        TEXT texto
        TEXT criado_em
    }

    TRAMITACOES {
        INTEGER id PK
        INTEGER processo_id FK
        INTEGER mesa_origem_id FK
        INTEGER mesa_destino_id FK
        INTEGER usuario_id FK
        TEXT observacao
        TEXT criado_em
    }

    PROCESSOS_ACESSOS_EXCLUSIVOS {
        INTEGER id PK
        INTEGER processo_id FK
        INTEGER usuario_id FK
        INTEGER concedido_por_id FK
        TEXT criado_em
    }

    PROCESSOS_ANEXADOS {
        INTEGER id PK
        INTEGER processo_principal_id FK
        INTEGER processo_anexado_id FK_UK
        INTEGER mesa_id FK
        INTEGER usuario_id FK
        TEXT criado_em
    }

    PROCESSOS_RELACIONADOS {
        INTEGER id PK
        INTEGER processo_id FK
        INTEGER processo_rel_id FK
        TEXT tipo_relacao
        INTEGER criado_por_id FK
        TEXT criado_em
    }

    MARCADORES {
        INTEGER id PK
        INTEGER mesa_id FK
        TEXT nome
        TEXT cor
        TEXT icone
        TEXT descricao
    }

    PROCESSO_MARCADORES {
        INTEGER id PK
        INTEGER processo_id FK
        INTEGER marcador_id FK
    }

    MARCADORES_HISTORICO {
        INTEGER id PK
        INTEGER usuario_id FK
        INTEGER setor_id FK
        INTEGER mesa_id FK
        INTEGER processo_id FK
        TEXT acao
        TEXT descricao
        TEXT criado_em
    }

    BLOCOS_ASSINATURA {
        INTEGER id PK
        INTEGER mesa_id FK
        TEXT nome
        TEXT descricao
        INTEGER gerente_id FK
        INTEGER criado_por_id FK
        TEXT criado_em
    }

    BLOCO_ASSINATURA_DOCUMENTOS {
        INTEGER id PK
        INTEGER bloco_id FK
        INTEGER processo_id FK
        INTEGER documento_editorial_id FK_UK
        INTEGER usuario_id FK
        TEXT criado_em
    }

    MARCADORES_BLOCO_ASSINATURA {
        INTEGER id PK
        INTEGER bloco_id FK
        TEXT nome
        TEXT cor
        INTEGER criado_por_id FK
    }

    BLOCO_ASSINATURA_DOCUMENTO_MARCADORES {
        INTEGER documento_bloco_id PK
        INTEGER marcador_id PK
    }

    ASSINATURAS_DOCUMENTOS_EDITORIAIS {
        INTEGER documento_editorial_id PK
        INTEGER bloco_id FK
        INTEGER processo_id FK
        INTEGER gerente_id FK
        TEXT gerente_nome
        TEXT assinada_em
        TEXT codigo_verificacao UK
        INTEGER confirmada
    }

    CODIGOS_ASSINATURA_USADOS {
        TEXT codigo PK
        TEXT criado_em
    }

    SETORES ||--o{ MESAS : organiza
    SETORES ||--o{ USUARIOS : possui
    SETORES ||--o{ PROCESSOS : responsavel
    SETORES o|--o{ PROCESSOS : criacao
    SETORES ||--o{ MARCADORES_HISTORICO : setor

    MESAS ||--o{ PROCESSOS : atual
    MESAS ||--o{ PROCESSO_COMENTARIOS : contexto
    MESAS o|--o{ TRAMITACOES : origem
    MESAS ||--o{ TRAMITACOES : destino
    MESAS ||--o{ PROCESSOS_ANEXADOS : mesa_do_vinculo
    MESAS ||--o{ MARCADORES : define
    MESAS o|--o{ MARCADORES_HISTORICO : mesa
    MESAS ||--o{ BLOCOS_ASSINATURA : possui

    USUARIOS ||--o{ PROCESSOS : cria
    USUARIOS o|--o{ PROCESSOS : responsavel
    USUARIOS o|--o{ PROCESSOS : remove_sobrestamento
    USUARIOS ||--o{ DOCUMENTOS : envia
    USUARIOS ||--o{ DOCUMENTOS_EDITORIAIS : cria
    USUARIOS ||--o{ DOCUMENTOS_EDITORIAIS : atualiza
    USUARIOS ||--o{ HISTORICO : registra
    USUARIOS ||--o{ PROCESSO_HISTORICO : movimenta
    USUARIOS ||--o{ PROCESSO_COMENTARIOS : comenta
    USUARIOS ||--o{ TRAMITACOES : tramita
    USUARIOS ||--o{ PROCESSOS_ACESSOS_EXCLUSIVOS : recebe_acesso
    USUARIOS ||--o{ PROCESSOS_ACESSOS_EXCLUSIVOS : concede_acesso
    USUARIOS ||--o{ PROCESSOS_ANEXADOS : vincula
    USUARIOS ||--o{ PROCESSOS_RELACIONADOS : cria_relacao
    USUARIOS ||--o{ MARCADORES_HISTORICO : altera_marcador
    USUARIOS o|--o{ BLOCOS_ASSINATURA : gerente
    USUARIOS ||--o{ BLOCOS_ASSINATURA : cria_bloco
    USUARIOS ||--o{ BLOCO_ASSINATURA_DOCUMENTOS : inclui_documento
    USUARIOS ||--o{ MARCADORES_BLOCO_ASSINATURA : cria_marcador
    USUARIOS ||--o{ ASSINATURAS_DOCUMENTOS_EDITORIAIS : assina

    PROCESSOS ||--o{ DOCUMENTOS : contem
    PROCESSOS ||--o{ DOCUMENTOS_EDITORIAIS : contem
    PROCESSOS o|--o{ HISTORICO : evento
    PROCESSOS ||--o{ PROCESSO_HISTORICO : andamento
    PROCESSOS ||--o{ PROCESSO_COMENTARIOS : recebe
    PROCESSOS ||--o{ TRAMITACOES : movimentacao
    PROCESSOS ||--o{ PROCESSOS_ACESSOS_EXCLUSIVOS : acesso
    PROCESSOS ||--o{ PROCESSOS_ANEXADOS : principal
    PROCESSOS ||--o| PROCESSOS_ANEXADOS : anexado
    PROCESSOS ||--o{ PROCESSOS_RELACIONADOS : origem
    PROCESSOS ||--o{ PROCESSOS_RELACIONADOS : relacionado
    PROCESSOS ||--o{ PROCESSO_MARCADORES : marcado
    PROCESSOS o|--o{ MARCADORES_HISTORICO : historico_do_processo
    PROCESSOS ||--o{ BLOCO_ASSINATURA_DOCUMENTOS : enviado_ao_bloco
    PROCESSOS ||--o{ ASSINATURAS_DOCUMENTOS_EDITORIAIS : assinatura

    DOCUMENTOS o|--o{ DOCUMENTOS_EDITORIAIS : pdf_gerado
    DOCUMENTOS_EDITORIAIS ||--o{ BLOCO_ASSINATURA_DOCUMENTOS : aguarda_assinatura
    DOCUMENTOS_EDITORIAIS ||--o| ASSINATURAS_DOCUMENTOS_EDITORIAIS : assinatura
    BLOCOS_ASSINATURA ||--o{ BLOCO_ASSINATURA_DOCUMENTOS : contem
    BLOCOS_ASSINATURA ||--o{ MARCADORES_BLOCO_ASSINATURA : organiza
    BLOCOS_ASSINATURA ||--o{ ASSINATURAS_DOCUMENTOS_EDITORIAIS : assina
    MARCADORES ||--o{ PROCESSO_MARCADORES : aplica
    MARCADORES_BLOCO_ASSINATURA ||--o{ BLOCO_ASSINATURA_DOCUMENTO_MARCADORES : etiqueta
    BLOCO_ASSINATURA_DOCUMENTOS ||--o{ BLOCO_ASSINATURA_DOCUMENTO_MARCADORES : recebe_etiqueta
```

`historico` guarda auditoria geral e pode conter eventos ligados a processo; `processo_historico` alimenta o andamento. `processo_marcadores` e `bloco_assinatura_documento_marcadores` representam relações muitos-para-muitos. `schema_migrations` e `codigos_assinatura_usados` não possuem relações com outras tabelas.

Restrições compostas relevantes: acesso exclusivo é único por processo e usuário; um processo vinculado só pode pertencer a um vínculo; cada par de processos relacionados e cada par processo/marcador é único. Um documento editorial só pode estar em um bloco de assinatura por vez.

Para alterar o esquema, use uma nova versão em `migrations.py`; `repository.py` apenas executa as migrações pendentes.
