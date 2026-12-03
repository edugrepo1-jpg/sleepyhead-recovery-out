# Sleepyhead Recovery Out

Repositório público do Project Sleepyhead para compilar a recovery Android 16 dos Galaxy Exynos 990.

1. Abra **Actions → Build Sleepyhead Recovery (Android 16) → Run workflow**.
2. Selecione `r8s`, `x1s`, `y2s`, `z3s`, `c1s`, `c2s` ou `all`. O alvo padrão é o `r8s`.
3. Após uma execução bem-sucedida, baixe o artefato `sleepyhead-native-candidate-<alvo>` na página da execução. Ele contém a imagem, o relatório de verificação e o arquivo `SHA256SUMS`.

A build usa fontes públicas fixadas no [workflow](.github/workflows/recovery.yml) e no [manifesto de recovery](QuantumROM/patches/coloros/ota/recovery/native/sources.xml). Os certificados versionados são as âncoras públicas que a recovery usa para verificar pacotes OTA. A build gera candidatos com `hardwareQualified: false` até a homologação física.

Os avisos e licenças das fontes usadas no build vêm dos respectivos projetos fixados no manifesto. Os arquivos originais do Manrope são acompanhados de sua [licença](QuantumROM/patches/coloros/ota/recovery/theme/manrope-license.txt).
