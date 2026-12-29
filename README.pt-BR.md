# Native Hub

[English](README.md) · [Native Projects](https://fabegalo.github.io/native-projects/)

Instale, atualize e abra os launchers individuais dos onze projetos Native em um só lugar.

**[Baixar Native Hub](https://github.com/fabegalo/native-hub/releases)** · Extraia o arquivo inteiro e abra o aplicativo. Python e Qt já vêm no pacote. As instruções de desenvolvimento abaixo são para colaboradores.

![Catálogo no Windows](docs/catalog.png)

Em **Ajustes**, escolha a pasta de instalação. Em **Catálogo**, clique em **Instalar** e depois em **Abrir**. Cada console mantém seus próprios requisitos, jogos, BIOS e saves.

Aparecem apenas os pacotes oficiais compatíveis com o sistema e a arquitetura. O Hub confere tamanho e SHA-256 publicados no GitHub. As prévias vêm habilitadas. A atualização automática dos consoles é opcional. O próprio Hub busca versões estáveis ao iniciar, confere o pacote e testa a atualização em outra pasta. Reabra pelo mesmo atalho para usar a nova versão. Se ela falhar ao iniciar, o Hub anterior continua disponível. O catálogo fica em cache por uma hora. Use o botão de atualização para consultar antes disso.

O Hub gerencia apenas os projetos que ele instalou na pasta selecionada. Trocar de pasta não move dados. O menu **⋯** permite verificar arquivos e desinstalar mantendo arquivos adicionados ou alterados. Feche o console antes de atualizar. Se um arquivo alterado entrar em conflito, guarde uma cópia antes de resolver.

## Executar a partir do código

Use Python 3.13 em um ambiente virtual.

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests
python main.py
python build.py
```

Mantenha a pasta `.local/dist/native-hub` inteira. No Windows, abra `native-hub.exe`. Em Linux e macOS, use `./native-hub`. Os testes reais com pacotes dos consoles foram feitos no Windows x64.
