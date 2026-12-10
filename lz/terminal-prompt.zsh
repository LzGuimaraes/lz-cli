if [[ $TERM == xterm* && -n ${GNOME_TERMINAL_SCREEN-} ]]; then
    if [[ -n ${NO_COLOR-} ]]; then
        PROMPT='luiz@basalto %24<...<%~%<< %(?..[%?])'
    else
        PROMPT='%F{#213B4B}@CAP_LEFT@%f%K{#213B4B}%F{#76E0D1} luiz@basalto %f%k%F{#213B4B}@CAP_RIGHT@%f %F{#24364D}@CAP_LEFT@%f%K{#24364D}%F{#C5D0DF} %24<…<%~%<< %f%k%F{#24364D}@CAP_RIGHT@%f %(?..%F{#F3AAB4}[%?]%f)'
    fi
    PROMPT+=$'\n'
    if [[ -n ${NO_COLOR-} ]]; then
        PROMPT+='❯ '
    else
        PROMPT+='%F{#76E0D1}❯%f '
    fi
fi
