#!/bin/bash
set -eu
click(){ xdotool mousemove "$1" "$2" click 1; sleep .38; }
panel(){ xdotool search --onlyvisible --name 'Orion AI · Assistente' || true; }
shown(){ for i in {1..100};do [ -n "$(panel)" ] && return 0;sleep .1;done; test -n "$(panel)" || { echo "Doveva essere aperto $y";exit 1; }; }
hidden(){ for i in {1..20};do [ -z "$(panel)" ] && break;sleep .1;done; test -z "$(panel)" || { echo "Doveva essere nascosto $y";exit 1; }; }
for y in 75 175 275 375;do
 click 120 "$y";shown
 click 1250 614;shown
 click 120 "$y";hidden
 click 120 "$y";shown
 click 120 475;hidden
 click 120 "$y";shown
 click 1538 111;shown
 xprop -id "$(panel)" _NET_WM_STATE|grep -q '_NET_WM_STATE_ABOVE'
 click 120 475;shown
 click 1510 111;hidden
 click 120 "$y";shown
 click 890 823;hidden
 echo "PASS $y"
done
