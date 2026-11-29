<p align="center">
  <img src="04_ARTE/CARATULA_OFICIAL_HD.png" alt="PUNKS DON&#39;T DIE — Carátula oficial ZX Spectrum 128K" width="460">
</p>

# PUNKS DON'T DIE — V1.0 oficial

**ZX Spectrum 128K · Tony C. Ware · 2026**

Tres fases. Tres jefes. Tres libras.

Arcade de lucha lateral, monocromo durante la acción, título y final ilustrados en color. Tres escenarios de 816 × 160 píxeles, música y efectos AY, una sesión de carga.

## Jugar

Abrir `01_JUEGO/PUNKS_DONT_DIE_V1.0.tap` en un Spectrum 128K (modo 48 BASIC) y ejecutar `LOAD ""`. No se necesita multicarga entre fases. O/P: izquierda/derecha; Q: salto; A: agacharse; SPACE: golpe y confirmación. Kempston compatible. Mantener dirección y fuego para liberarse de un agarre.

En título, teclas 1–3 para selección de fase; abajo, soltar, abajo, soltar, fuego para invencibilidad. Soltar y volver a pulsar fuego. Entre fases, esperar un segundo y pulsar fuego. Tras el final, fuego para volver al título.

## Reparto oficial

- SID — protagonista.
- Punki de Postal — matón de agarres.
- Asesino — enmascarado con pistola.
- Dinamita — peligro ambiental.
- NO FUTURE: John, el Heavy.
- TOXIC SOCIETY: «Motosierra» Tony Kowalsky.
- GOD SAVE NOBODY: Jesús Cristo Mal.

## Contenido

- `01_JUEGO`: TAP oficial, byte por byte idéntica a la compilación V0.15 aprobada.
- `02_CODIGO`: generador Z80, compresor, binarios, mapas fuente necesarios, gráficos seleccionados, pruebas y script de reconstrucción.
- `03_ATLAS`: fotogramas nativos de datos cargados (PNG RGBA de 48×48), tablas JSON, mapas finales, fuente, HUD, SCR y volcados del simulador.
- `04_ARTE`: carátula HD y conceptos de los personajes; arte editorial del título y final. Los recortes conceptuales no son sprites del juego.
- `05_DOCUMENTACION`: dossier PDF de 26 páginas y registro de verificación.

## Reconstruir

```sh
cd 02_CODIGO
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python reconstruir_v1.py
```

El generador produce un archivo con nombre interno V15; el script comprueba su SHA-256 y exporta la V1.0. No hay cambio de juego. Los identificadores internos `pistolitas` y otros nombres de desarrollo se conservan para reproducibilidad; la nomenclatura oficial está en este README y el dossier. Los mapas fuente completos se necesitan para reconstruir los recortes de 816 píxeles. No se incluyen las fases eliminadas ni sus jefes.

Las pruebas automatizadas pasaron en la reconstrucción de archivo. El simulador de instrucciones no sustituye una prueba de carga ROM, sonido o temporización ULA. El autor aprobó la versión jugada y la declaró oficial.

## Licencias

El código se distribuye bajo MIT (LICENSE). Los recursos artísticos, marca y música se rigen por DERECHOS.md.

**SHA-256 TAP:** `4ca6c0be874a6d053fc5e33560e1572153712b32dbe9d1ed047f65edfc638458`
