-- Status sem_arquivo passa a seguir a cascata da fase 6 (2026-11-23).
--
-- Antes: contrato sem arquivo "Contrato" nem "Nota de Empenho" fechava sem_arquivo,
-- mesmo tendo "Outros Documentos", que a fase 6 le (contrato cadastrado no tipo errado).
-- Agora: sem_arquivo = nada para ler pela cascata de file_rules.READ_TIERS.
--
-- Este script devolve a `pendente` os documentos ja fechados como sem_arquivo que tem
-- arquivo da cascata. Nao chama o PNCP: os links ja estao em `arquivos`. Depois rode
--
--     uv run pncp-collector detalhar --only-step D
--
-- para fecha-los (ok, sem_homologado...) pelo estado da compra.
-- Idempotente. No banco de 2026-11-23: 3.488 contratos e 0 atas.

UPDATE contratos d
   SET detail_status = 'pendente', detail_error = NULL
 WHERE d.detail_status = 'sem_arquivo'
   AND EXISTS (
       SELECT 1 FROM arquivos a
        WHERE a.documento_tipo = 'contrato'
          AND a.documento_id = d.numero_controle_pncp
          AND btrim(a.tipo_documento_nome) IN ('Contrato', 'Nota de Empenho', 'Outros Documentos'));

UPDATE atas d
   SET detail_status = 'pendente', detail_error = NULL
 WHERE d.detail_status = 'sem_arquivo'
   AND EXISTS (
       SELECT 1 FROM arquivos a
        WHERE a.documento_tipo = 'ata'
          AND a.documento_id = d.numero_controle_pncp_ata
          AND btrim(a.tipo_documento_nome) IN
              ('Ata de Registro de Preços', 'Ata de Registro de Preço', 'Outros Documentos'));
