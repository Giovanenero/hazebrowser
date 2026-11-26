@echo off
rem Roda DENTRO do Windows Sandbox (LogonCommand do hazebrowser.wsb).
rem Python vem do PC hospedeiro (pasta so-leitura). O Chrome e COPIADO para o disco do Sandbox: rodando direto da
rem pasta compartilhada ele fica tao lento que a pagina estoura tempo (audio, worker, webGPU) e a porta CDP nao abre.
rem Resultados vao para C:\saida (gravavel, aparece no hospedeiro).
set PYTHONDONTWRITEBYTECODE=1
set PYTHONIOENCODING=utf-8
set PY=C:\python\python.exe
set T=C:\motor\testes
set OUT=C:\saida
set MOTOR_SAIDA=C:\saida
set HAZE_SEM_PROXY=1
rem vGPU do Sandbox: sem flags = 0,1-0,9 quadro/s e mouse travando 3-5 s; --disable-gpu = WebGL "Microsoft Basic
rem Render Driver" (cara de VM). Intel + composicao por software = 46 quadros/s, placa real (medir_velocidade.py).
set HAZE_ARGS_EXTRA=--force_low_power_gpu --disable-gpu-compositing
echo inicio %date% %time% > %OUT%\00_status.txt

robocopy "C:\chrome_host" "C:\Program Files\Google\Chrome\Application" /E /NFL /NDL /NJH /NJS /NP > %OUT%\copia_chrome.txt
echo chrome copiado %date% %time% >> %OUT%\00_status.txt

rem sessao remota do Sandbox desliga as animacoes do Windows -> Chrome responde prefers-reduced-motion: reduce
%PY% -c "import ctypes;ctypes.windll.user32.SystemParametersInfoW(0x1043,0,1,3)"

curl.exe -s -m 15 https://api.ipify.org > %OUT%\ip_publico.txt 2>&1

%PY% %T%\t_headless_identidade.py > %OUT%\identidade.txt 2>&1
%PY% %T%\t_bateria_sites.py --saida %OUT%\bateria.json > %OUT%\bateria.txt 2>&1
%PY% %T%\t_fingerprint_scan.py --rodadas 1 --saida %OUT%\fingerprint_scan.json > %OUT%\fingerprint_scan.txt 2>&1

echo fim %date% %time% >> %OUT%\00_status.txt
