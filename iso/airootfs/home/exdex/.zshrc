# ExdexOS interactive shell
export EDITOR=${EDITOR:-/usr/bin/giga} VISUAL=${VISUAL:-/usr/bin/giga}
bindkey -e
HISTFILE=${ZDOTDIR:-$HOME}/.zsh_history
HISTSIZE=20000
SAVEHIST=10000
setopt share_history hist_ignore_dups hist_ignore_space
autoload -Uz compinit
compinit -i

PROMPT='%F{blue}%~%f %# '
if [[ -r /usr/share/exdex-zsh/powerlevel10k/powerlevel10k.zsh-theme ]]; then
  source /usr/share/exdex-zsh/p10k.zsh
  source /usr/share/exdex-zsh/powerlevel10k/powerlevel10k.zsh-theme
fi
