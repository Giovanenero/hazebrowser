@echo off
rem Mede a velocidade do Chrome dentro do Sandbox (abrir, quadros/s, resposta ao mouse), com e sem placa de video.
set PYTHONDONTWRITEBYTECODE=1
set PYTHONIOENCODING=utf-8
set PY=C:\python\python.exe
set OUT=C:\saida
set HAZE_SEM_PROXY=1
echo inicio %date% %time% > %OUT%\00_status.txt
robocopy "C:\chrome_host" "C:\Program Files\Google\Chrome\Application" /E /NFL /NDL /NJH /NJS /NP > %OUT%\copia_chrome.txt
echo chrome copiado %date% %time% >> %OUT%\00_status.txt
wmic cpu get NumberOfLogicalProcessors > %OUT%\cpu.txt 2>&1
%PY% C:\motor\testes\sandbox\medir_velocidade.py %OUT%\velocidade.json > %OUT%\velocidade.txt 2>&1
echo fim %date% %time% >> %OUT%\00_status.txt
