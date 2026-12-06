pkill -f "[u]sr/lib/chromium/chrome"; pkill -x Xorg
for i in $(seq 1 30); do ps -e -o args | grep -q "[u]sr/lib/chromium/chrome" || break; sleep 2; done
P=/root/.config/chromium-x/Default/Preferences
[ -f $P ] && sed -i -e 's/"exit_type":"[A-Za-z]*"/"exit_type":"Normal"/' -e 's/"exited_cleanly":false/"exited_cleanly":true/' $P && grep -o '"exit_type":"[A-Za-z]*"' $P
rm -rf /tmp/* /tmp/.X* /root/.hurd-autox*; rm -f /run/hurd-autox.done
sed -i "/^ssh: /d" /etc/issue
find /var/log -type f -exec truncate -s 0 {} \;
rm -f /root/.bash_history
sync
