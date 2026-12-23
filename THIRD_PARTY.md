# Third-party inventory · 第三方依赖清单

Local inspection of the installed distributions and lockfile, 2026-12-15. RoboLens is distributed under the [RoboLens Attribution License 1.0](LICENSE.en.md). The [Chinese text](LICENSE) controls. This inventory records metadata and distribution boundaries. It does not grant rights in any dependency or dataset.

## Bundled browser assets · 随包前端资源

Vite writes [the license texts](src/robolens/static/assets/licenses.txt) with every build. Keep that file next to the shipped assets. The runtime bundle uses React and React DOM 19.3.1 and scheduler 0.28.0 (MIT), plus lucide-react 0.552.0 (ISC, with MIT portions from Feather). Local inspection of web/package-lock.json found license and integrity entries for all 76 dependency entries. The four runtime packages match the generated notice. Developer tools and node_modules are excluded from the archives.

## Python dependencies · 独立安装的 Python 依赖

The following versions were inspected in the verification environment. Installers resolve dependencies separately. No third-party binary wheels, FFmpeg binaries or virtual environments are included in the RoboLens archive.

| Dependency | Version tested | Declared license expression |
| --- | --- | --- |
| PyArrow | 26.0.1 | Apache-2.0 |
| PyAV | 19.1.0 | BSD-3-Clause |
| Pillow | 13.0.0 | MIT-CMU |
| NumPy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| FastAPI | 0.168.0 | MIT |
| Pydantic | 2.14.4 | MIT |
| Uvicorn | 0.57.0 | BSD-3-Clause |
| pytest, HTTPX (tests) | 9.2.0, 0.29.0 | MIT, BSD-3-Clause |

For a specific environment inspect installed distribution metadata and the license files supplied by those distributions, including transitive native components. Review the actual multimedia builds separately before distributing an offline bundle or desktop executable. No vulnerability database audit or legal opinion is included.

## Datasets · 数据边界

The [snapshot manifest](docs/public_samples.json) records repository identifiers, pinned revisions, file hashes and license labels for local verification. The source archive includes the manifest only. No public dataset files, lab material, personal reviews or generated user reports are bundled. The demo is generated locally by the project code from mathematical patterns. It requires no media download.

本清单区分前端内置组件和用户环境另行安装的依赖。项目自身适用 [RoboLens 署名许可 1.0](LICENSE)，署名示例见 [NOTICE.md](NOTICE.md)。公开样本仅用于本地自查，未打包原始文件。发布前应由权利人确认项目权属、许可及分发范围。
