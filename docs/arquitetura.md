# Arquitetura

O navegador recebe a interface HTML do servidor Python local. As requisições autenticadas pelo segredo efêmero da sessão do servidor passam por rotas locais para modelos, catálogo de skills e laboratório.

O servidor inicia o OpenCode como processo e acompanha a resposta e os sinais de progresso. A interface organiza a colaboração e mantém os registros de gestão e as aulas em armazenamento local do navegador.

O desenvolvimento por etapas guarda os arquivos e o índice da próxima etapa em IndexedDB. O usuário pode retomar um projeto salvo e baixar seus arquivos em ZIP.

O laboratório oferece prévias de sites e execução condicionada aos recursos disponíveis no ambiente. O teste de prévia verifica aspectos básicos de carregamento, sem substituir testes funcionais completos.

## Decisões e próximos passos

- A distribuição atual usa um servidor e uma página HTML grandes. Separar os módulos de interface e integração facilita manutenção e testes.
- Testes de provedores reais dependem de configuração e disponibilidade externas.
- O histórico do navegador é local. Sincronização entre dispositivos exigiria armazenamento e controles de acesso próprios.
- Antes de hospedar publicamente, revisar o modelo de ameaças, autenticação, isolamento de execução e tratamento de segredos.
