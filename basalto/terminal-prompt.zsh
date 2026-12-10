if [[ $TERM == xterm* && -n ${GNOME_TERMINAL_SCREEN-} ]]; then
    if [[ -n ${NO_COLOR-} ]]; then
        PROMPT='%n@%m %~ %(?..[%?] )%(#.#.$) '
    else
        PROMPT='%F{#185065}%f%K{#185065}%F{#C2F8FA}›%f%F{#185065}%K{#17374D}%f%F{#7CF0F2} %n@%36>…>%m%>> %f%F{#17374D}%K{#233D60}%f%F{#D7EBFF} %20<…<%~%<< %f%k%F{#233D60}%f %(?..%F{#FFA9B3}[%?]%f )%F{#D0AFFF}%(#.#.$)%f '
    fi
fi
