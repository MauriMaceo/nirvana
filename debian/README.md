# Empaquetado Debian (T9)

## Decisiones

- **source/format `3.0 (native)`**: el paquete se genera desde un payload ya
  construido (onedir de PyInstaller) y no hay tarball upstream ni parches
  quilt; native evita mantener una serie de orig/debian separada.
- **Sin `postinst`/`prerm`**: debhelper inyecta los triggers de
  desktop-file-utils e iconos vía `${misc:Depends}`, así que no hay acciones
  de post-instalación propias. Desinstalar no toca `~/.config/nirvana`,
  `~/.local/share/nirvana` ni `~/.local/state/nirvana`.
- **`/usr/bin/nirvana` es un symlink** a `/opt/nirvana/Nirvana`: no fuerza
  ninguna variable `NIRVANA_*` ni entorno de desarrollo; el usuario
  conserva su entorno intacto.
- **Build-Depends debhelper-compat (= 13)** para la ruta de build completa.
  El script local usa esa ruta cuando `dh` está disponible y un fallback con
  `dpkg-deb --build` cuando no lo está; el fallback es solo para
  verificación local y el artefacto de CI sale siempre de
  `dpkg-buildpackage`.
- **Dependencias explícitas**: el payload congela sus bibliotecas privadas
  en `/opt/nirvana`, así que `dh_makeshlibs`/`dh_shlibdeps` se desactivan y
  `debian/control` declara solo las bibliotecas externas reales (glibc,
  EGL/GL, DRM, Wayland, XCB, libstdc++ y libgcc). Evita autoconsultas
  inválidas del tipo `libkrb5support0 (= 0.1.0-1)`.
- **Sin post-proceso de ELF**: `dh_dwz` y `dh_strip` se desactivan sobre
  el payload congelado. Sin `.debug_info`, `dwz` 0.16 reescribe los ELF y
  provoca `SIGBUS` al arrancar la app instalada; `objcopy` además falla en
  `libonnxruntime.so`.
- **Maintainer placeholder** `mauri@example.invalid`: **pendiente de
  resolver antes de publicar**; sustituir en `debian/control`,
  `debian/changelog` y en el `Maintainer` del fallback de
  `packaging/build_deb.sh` por el correo real del responsable.
- **`/opt/nirvana` es una desviación aceptada de Debian Policy**
  (ruta no estándar): se mantiene porque el paquete es personal, de
  payload congelado autocontenido, y no está pensado para el archivo de
  Debian. En CI, `lintian` corre **solo informativo** (`--info`, sin
  umbral de fallo) para dejar constancia de los avisos sin bloquear el
  merge; revisarlos antes de cualquier publicación pública.

## Construcción

```bash
packaging/build_deb.sh              # construye dist/linux/nirvana_<ver>_amd64.deb
packaging/build_deb.sh -RequireDeb  # igual, pero exit 1 si faltan herramientas
```

El script regenera iconos si hace falta, reconstruye el onedir si no
existe, monta el staging con `debian/`, `scripts/nirvana.desktop`, los
iconos y `dist/linux/Nirvana`, y deja el `.deb` en `dist/linux/`.

## Verificación local mínima

```bash
dpkg-deb -I dist/linux/nirvana_0.1.0-1_amd64.deb
dpkg-deb -c dist/linux/nirvana_0.1.0-1_amd64.deb | less
```

La instalación real (`dpkg -i`, arranque `--no-voice` offscreen,
`dpkg -r`, restos) se valida en CI (`build.yml`) sobre el runner Ubuntu LTS;
la prueba interactiva con audio/escritorio real queda recomendada antes de
publicar.
