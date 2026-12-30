# Firma

**Espaço de desenvolvimento com agentes de IA e escritório em pixel art.**

A Firma reúne uma equipe virtual em uma interface local. Você pode planejar uma tarefa em reunião, encaminhar o trabalho ao desenvolvedor, acompanhar as etapas e testar a entrega no laboratório.

![Escritório virtual da Firma](docs/imagens/escritorio.webp)

## O que você pode fazer

- **Escritório virtual** · Acompanhe os funcionários e abra a ficha de cada agente.
- **Reuniões** · Organize o pedido e encaminhe o material ao responsável pela execução.
- **Desenvolvimento por etapas** · Salve o progresso e retome projetos para continuar a entrega.
- **Laboratório** · Edite arquivos, execute prévias de sites e exporte projetos. A execução de outras linguagens depende do ambiente.
- **Sala de aula** · Instale ou ensine habilidades e selecione os funcionários que devem recebê-las.
- **RH e memória** · Personalize personagens, funções e instruções, com cadernos de habilidades por agente.
- **Modelos** · Configure provedores e selecione modelos para os funcionários pelo OpenCode.

## Uma entrega no laboratório

O exemplo mostra uma interface de agendamento escolar aberta ao lado do código. O laboratório permite inspecionar a prévia e solicitar correções.

![Laboratório com código e prévia do Colégio Sabiá](docs/imagens/laboratorio.webp)

## Ensino e personalização

| Sala de aula | Ficha do agente |
| --- | --- |
| ![Sala de aula](docs/imagens/sala-de-aula.webp) | ![Ficha do Davi](docs/imagens/davi.webp) |

A sala de aula permite selecionar alunos e reunir habilidades em uma aula. A ficha reúne a função, as instruções e o caderno do agente.

### RH

![Personalização de um funcionário](docs/imagens/rh.jpeg)

## Como funciona

1. Inicie o servidor Python e abra a interface no navegador.
2. Configure o OpenCode e escolha um modelo disponível.
3. Crie uma tarefa e organize o pedido em reunião.
4. Encaminhe a tarefa ao desenvolvedor e acompanhe o progresso.
5. Abra a entrega no laboratório, teste a prévia e exporte os arquivos.

## Executar localmente

Requisitos principais

- Python 3.10 ou superior
- Navegador moderno
- OpenCode instalado e disponível no PATH para integração com os modelos

Na pasta do projeto

```bash
opencode --version
python3 firma.py
```

No Windows, use `python firma.py` se o comando `python3` não estiver disponível. Abra [http://127.0.0.1:8765/](http://127.0.0.1:8765/). Para encerrar, pressione Ctrl+C no terminal.

O laboratório de outras linguagens pode exigir ferramentas adicionais. Confira os avisos antes de instalar dependências.

## Tecnologias e estrutura

Python no servidor local, HTML, CSS e JavaScript na interface, OpenCode para integração com modelos e IndexedDB para projetos salvos.

```text
firma.py             Servidor e integração
web/index.html       Estrutura da interface
web/office.css       Estilo original do escritório
web/office.js        Escritório, personagens e navegação
web/skills-chat.js   Skills, aulas, conversas e registros
web/meetings-photos.js Reuniões, tarefas e fotos
web/models-execution.js Modelos, requisições e laboratório
web/delivery-workspace.js Entregas, colaboração e exportação
web/management.js    Gestão e memória
web/project-stages.js Desenvolvimento por etapas
docs/                Arquitetura e imagens
tests/               Verificações automatizadas
tools/               Geração da distribuição portátil
```

## Verificações

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile firma.py
python3 tests/check_frontend.py
node tests/test_workflows.js
python3 tools/build_standalone.py
```

As verificações de JavaScript requerem Node.js. Os testes HTTP são locais e o fluxo de etapas usa armazenamento simulado. Nenhum teste exige chamadas pagas. A disponibilidade dos provedores e a aparência em um navegador real precisam ser verificadas no ambiente do usuário.

O gerador cria `dist/Firma-OpenCode.py`, que pode ser executado sozinho com o mesmo endereço local. O servidor monta os arquivos de interface em um único HTML para conservar a ordem de inicialização e a compatibilidade com dados já salvos.

## Limites conhecidos

A Firma é um protótipo local. Dados de gestão e aulas ficam no navegador. Exporte entregas importantes antes de limpar seus dados. A disponibilidade e as cotas dos modelos dependem do provedor.

O servidor não foi preparado para exposição pública. Não inclua chaves ou dados privados em tarefas e exemplos. A execução de código gerado exige cuidado e o isolamento depende do ambiente.

Veja [arquitetura e decisões](docs/arquitetura.md) para mais detalhes.
