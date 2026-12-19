# Padrões de dado pessoal e link interno que não podem entrar no Git (ver CLAUDE.md, LGPD).
# Formato: rótulo|expressão regular estendida (grep -E)
PADROES='CPF formatado|[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}
CPF sem pontuação (11 dígitos)|(^|[^0-9])[0-9]{11}([^0-9]|$)
número de processo (CNJ)|[0-9]{7}-?[0-9]{2}\.?[0-9]{4}\.?[0-9]\.?[0-9]{2}\.?[0-9]{4}
número de OAB|[0-9]{4,6} ?/? ?PR([^A-Za-z]|$)
e-mail|[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}([^A-Za-z0-9-]|$)
link do SharePoint|sharepoint\.com
link de planilha Google|docs\.google\.com/(spreadsheets|document)
link do Trello|trello\.com/[bc]/
link de login com parâmetros|sso\.tjpr\.jus\.br/.*(state|nonce|code_challenge)=
senha ou token|(senha|password|passwd|secret|token)["'"'"']?[[:space:]]*[:=][[:space:]]*["'"'"']?[A-Za-z0-9]'
# E-mails liberados (endereços sem dono real)
EMAILS_LIBERADOS='noreply@anthropic\.com|users\.noreply\.github\.com|@example\.com|@exemplo\.com'
