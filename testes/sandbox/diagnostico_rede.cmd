@echo off
rem Diagnostico de rede DENTRO do Sandbox: proxy, DNS, curl e o net-log do Chrome numa pagina simples.
set OUT=C:\saida
echo inicio %date% %time% > %OUT%\00_status.txt
(
  echo ===== ipconfig & ipconfig /all
  echo ===== winhttp & netsh winhttp show proxy
  echo ===== proxy do usuario & reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings"
  echo ===== nslookup & nslookup example.com
  echo ===== curl http & curl.exe -sS -v -m 20 -o NUL http://example.com/
  echo ===== curl https & curl.exe -sS -v -m 20 -o NUL https://example.com/
) > %OUT%\rede.txt 2>&1
"C:\Program Files\Google\Chrome\Application\chrome.exe" --headless=new --no-first-run --user-data-dir=%TEMP%\p_diag --log-net-log=%OUT%\netlog.json --net-log-capture-mode=Default --dump-dom https://example.com/ > %OUT%\chrome_dom.txt 2> %OUT%\chrome_err.txt
echo fim %date% %time% >> %OUT%\00_status.txt
