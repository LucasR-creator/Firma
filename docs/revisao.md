# Revisão da Firma

A revisão mantém o servidor em 127.0.0.1:8765, a estrutura HTML do escritório,
os nomes dos bancos IndexedDB, as chaves de armazenamento e os formatos de
dados existentes. O código da interface é montado na mesma ordem de antes.

## Nomes de funções

| Nome anterior | Nome atual |
| --- | --- |
| name27 | floorDisplayName |
| photos34 (função) | copyProjectPhotos |
| write35 | writeSkillMaterials |
| job32 | classifyAgentRole |
| suggested32 | suggestModelForAgent |
| reserves32 | fallbackModelsForAgent |
| mergeDraft30 | mergePartialResponse |
| nextMessages30 | buildContinuationMessages |
| open35 | openSkillLibrary |
| hr26 | openHiringPanel |
| cached29 | read_cached_model_names |
| publish29 | publish_model_catalog |

Outros nomes de funções também foram ajustados. O campo de dados
`photos34`, identificadores de elementos, classes CSS e chaves antigas de
armazenamento permanecem quando necessários para compatibilidade.

## Validação local

- 18 testes Python, incluindo HTTP real, token, requisições inválidas,
  bloqueio de modelo pago, SQL e ZIP.
- Sintaxe do JavaScript completo.
- Testes em Node com dependências simuladas, incluindo a ata da reunião,
  repasse de contexto, cópia de fotos e retomada após falha.
- Compilação e inicialização do arquivo portátil, com teste SQL via HTTP.

Não foi possível testar um navegador real neste ambiente, porque o executável
Chromium não estava instalado por completo. OpenCode e Ollama também não
foram testados contra provedores reais. Antes de substituir a versão de uso
diário, teste o escritório, a reunião, o envio ao Davi e a abertura dos projetos
salvos usando a mesma origem no navegador. Exporte projetos importantes antes
de limpar dados do navegador. A versão principal no GitHub permanece intacta.
