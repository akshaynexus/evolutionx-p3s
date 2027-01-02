# Sourced by the Magisk or KernelSU Next module installer.
# System partitions are read-only, so nothing is deleted. Each listed app's
# folder is covered by an empty one, which disabling this module undoes.
LIST=${DEBLOAT_LIST:-/sdcard/Download/debloat.txt}
PREVIOUS=${DEBLOAT_PREVIOUS:-/data/adb/modules/p3s_debloat/removed.list}

[ -f "$LIST" ] || abort "! Create Download/debloat.txt with one package name per line, then install again"

REPLACE=
count=0
: > "$MODPATH/removed.list"
# tr drops the carriage returns that Windows editors add.
for package in $(sed 's/#.*//' "$LIST" | tr -d '\r'); do
  # An app this module already hides is unknown to Android, so reuse its folder.
  dir=$(awk -v p="$package" '$1 == p { print $2; exit }' "$PREVIOUS" 2>/dev/null)
  if [ -z "$dir" ]; then
    apk=$(pm path "$package" 2>/dev/null | head -n 1)
    apk=${apk#package:}
    case "$apk" in
      "") ui_print "- Skipped $package: not installed"; continue ;;
      /data/*) ui_print "- Skipped $package: uninstall its updates first (or it is not a system app)"; continue ;;
    esac
    dir=${apk%/*}
  fi
  case "$dir" in
    /system/app/?* | /system/priv-app/?*) target=$dir ;;
    /product/app/?* | /product/priv-app/?* | /system_ext/app/?* | /system_ext/priv-app/?*) target=/system$dir ;;
    *) ui_print "- Skipped $package: unsupported location $dir"; continue ;;
  esac
  echo "$package $dir" >> "$MODPATH/removed.list"
  REPLACE="$REPLACE $target"
  count=$((count + 1))
done

[ "$count" -gt 0 ] || abort "! No listed app can be removed"
ui_print "- Removing $count app(s). Reboot to apply."
