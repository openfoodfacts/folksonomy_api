# Changelog

## [1.4.0](https://github.com/openfoodfacts/folksonomy_api/compare/v1.3.0...v1.4.0) (2027-01-01)


### Features

* adds ids as query param for getting specific product with key ([#330](https://github.com/openfoodfacts/folksonomy_api/issues/330)) ([5aedfb9](https://github.com/openfoodfacts/folksonomy_api/commit/5aedfb9b74d63cc26e1c847099435dba570a5f94))
* different keys product ids ([#333](https://github.com/openfoodfacts/folksonomy_api/issues/333)) ([d0ff72a](https://github.com/openfoodfacts/folksonomy_api/commit/d0ff72af504a9bce025d4ba90dab4a71c2b7dd09))
* make PostgreSQL port configurable ([#374](https://github.com/openfoodfacts/folksonomy_api/issues/374)) ([2392e24](https://github.com/openfoodfacts/folksonomy_api/commit/2392e249a2929e2dde6da8a48ec84822ce1c737d))


### Bug Fixes

* allow_methods must be explicit with allow_credentials ([#303](https://github.com/openfoodfacts/folksonomy_api/issues/303)) ([88de97e](https://github.com/openfoodfacts/folksonomy_api/commit/88de97e2d7ffb1117bfe09824812886f1d62477a))
* **deps:** update certifi to address CA compromise ([cbd0762](https://github.com/openfoodfacts/folksonomy_api/commit/cbd0762071222b1c5ca3687167ef8fd6e70d4039))
* **deps:** update FastAPI and Starlette ([5cbb903](https://github.com/openfoodfacts/folksonomy_api/commit/5cbb9037986d7932fd9a8563707fd115dc4cb3c1))
* **deps:** update filelock ([da18482](https://github.com/openfoodfacts/folksonomy_api/commit/da184828391a3cd498694b0d3191f685005692f3))
* describe product tag array responses in OpenAPI ([#438](https://github.com/openfoodfacts/folksonomy_api/issues/438)) ([7f94114](https://github.com/openfoodfacts/folksonomy_api/commit/7f94114a0fefddb7d63f162562b2f386304e9fe0))
* escape LIKE wildcards in /keys and /values search filters ([#395](https://github.com/openfoodfacts/folksonomy_api/issues/395)) ([29a68ce](https://github.com/openfoodfacts/folksonomy_api/commit/29a68ce135a64c70f73cf62fd217bf943e417fb0))
* handle non-JSON auth server responses in cookie authentication ([#410](https://github.com/openfoodfacts/folksonomy_api/issues/410)) ([6c7d3a1](https://github.com/openfoodfacts/folksonomy_api/commit/6c7d3a14186518688380ad5adbe3de660b361745))
* ignore case in the keys filter ([#464](https://github.com/openfoodfacts/folksonomy_api/issues/464)) ([6426d3e](https://github.com/openfoodfacts/folksonomy_api/commit/6426d3e4269ae9f0eb94652ad9969eefb891d113))
* ignore empty segments in comma-separated codes/keys parameters ([#449](https://github.com/openfoodfacts/folksonomy_api/issues/449)) ([085617b](https://github.com/openfoodfacts/folksonomy_api/commit/085617becc7acc0dc6f7805596b05e44e9041718))
* normalize old_value in value replace requests ([#456](https://github.com/openfoodfacts/folksonomy_api/issues/456)) ([6df2fc2](https://github.com/openfoodfacts/folksonomy_api/commit/6df2fc2041b1c3e1a5b421127fc2cc61754e0812))
* normalize product tag key case instead of stripping characters ([#444](https://github.com/openfoodfacts/folksonomy_api/issues/444)) ([b63c243](https://github.com/openfoodfacts/folksonomy_api/commit/b63c243f1f1afc22ffb942ffb2ca7121a552ae1b))
* preserve hyphens in product property lookups ([#391](https://github.com/openfoodfacts/folksonomy_api/issues/391)) ([56bcae9](https://github.com/openfoodfacts/folksonomy_api/commit/56bcae97e62fadcf3456ffc821e1091b9f447450))
* reject empty k in /products list endpoint ([#441](https://github.com/openfoodfacts/folksonomy_api/issues/441)) ([259e09d](https://github.com/openfoodfacts/folksonomy_api/commit/259e09d396f75725a673ada06f11ee25a96ed121))
* reject negative limits when listing property values ([#387](https://github.com/openfoodfacts/folksonomy_api/issues/387)) ([328cb16](https://github.com/openfoodfacts/folksonomy_api/commit/328cb16f3d0733b212483d3c1ce64625e49fa6ee))
* reject v without k in product stats ([#458](https://github.com/openfoodfacts/folksonomy_api/issues/458)) ([9e999eb](https://github.com/openfoodfacts/folksonomy_api/commit/9e999eb9e6daea649e93d0f588102ca6f486ad5d))
* require the auth server to return the user id ([#463](https://github.com/openfoodfacts/folksonomy_api/issues/463)) ([16a46c0](https://github.com/openfoodfacts/folksonomy_api/commit/16a46c0f6c2be90157bc0d0829fa4f5ce443657d))
* return 503 when the database connection is lost ([#462](https://github.com/openfoodfacts/folksonomy_api/issues/462)) ([ae6107e](https://github.com/openfoodfacts/folksonomy_api/commit/ae6107e741d3672b6babdb946b1eac3024e79e6f))
* return generic 503 when a product tag DB error has no pgerror ([#436](https://github.com/openfoodfacts/folksonomy_api/issues/436)) ([73f1f82](https://github.com/openfoodfacts/folksonomy_api/commit/73f1f82a10b0af127ceb5473fda7fceb74b64134))
* store auth tokens under the server-normalized user_id ([#460](https://github.com/openfoodfacts/folksonomy_api/issues/460)) ([7e4cf2d](https://github.com/openfoodfacts/folksonomy_api/commit/7e4cf2d0e8c5665d7ca9cdce238c50e408852ac1))
* Update merge conflict auto-labeling action and config ([9cf9540](https://github.com/openfoodfacts/folksonomy_api/commit/9cf9540f3cb9f670adff241468c8ed31a6775ef2))
* use configured auth server instead of request Host header ([#405](https://github.com/openfoodfacts/folksonomy_api/issues/405)) ([ea2fe7e](https://github.com/openfoodfacts/folksonomy_api/commit/ea2fe7e858d195d6df876b40d9dd6d38f94f708f))
* use the configured port and escape credentials in db-migration ([#454](https://github.com/openfoodfacts/folksonomy_api/issues/454)) ([37fa934](https://github.com/openfoodfacts/folksonomy_api/commit/37fa9347bc5f4fdb38bb450a9d24734493c6cf76))
* validate property names before moderator renames ([#393](https://github.com/openfoodfacts/folksonomy_api/issues/393)) ([e8bd7c8](https://github.com/openfoodfacts/folksonomy_api/commit/e8bd7c8be2cdf3d94c53fe3ff24115aa42ad987c))

## [1.3.0](https://github.com/openfoodfacts/folksonomy_api/compare/v1.2.2...v1.3.0) (2025-08-13)


### Features

* adds admin/moderator functions ([#302](https://github.com/openfoodfacts/folksonomy_api/issues/302)) ([04f2ec1](https://github.com/openfoodfacts/folksonomy_api/commit/04f2ec102271e33be7dc6cb70f38e5b0b041dc28))
* user roles ([#295](https://github.com/openfoodfacts/folksonomy_api/issues/295)) ([896b9f9](https://github.com/openfoodfacts/folksonomy_api/commit/896b9f981dc978705d58a5e4cd0023dc76161ad2))


### Bug Fixes

* adds correct container name to readme setup ([12a1702](https://github.com/openfoodfacts/folksonomy_api/commit/12a17027e1499e18cb761ff0d7fab6171dfe364c))
* adds correct container name to readme setup ([0b8ed92](https://github.com/openfoodfacts/folksonomy_api/commit/0b8ed928d48d9dc862cd754d55614921b0add6d5))

## [1.2.2](https://github.com/openfoodfacts/folksonomy_api/compare/v1.2.1...v1.2.2) (2025-07-07)


### Bug Fixes

* Small fixes to documentation for easier setup ([#278](https://github.com/openfoodfacts/folksonomy_api/issues/278)) ([69bfad7](https://github.com/openfoodfacts/folksonomy_api/commit/69bfad7ff99f49e15c1126db1367004d60d8ab96)), closes [#271](https://github.com/openfoodfacts/folksonomy_api/issues/271)

## [1.2.1](https://github.com/openfoodfacts/folksonomy_api/compare/v1.2.0...v1.2.1) (2025-06-23)


### Bug Fixes

* adds fix for mistaken code for /auth API endpoint ([#288](https://github.com/openfoodfacts/folksonomy_api/issues/288)) ([59ab4fa](https://github.com/openfoodfacts/folksonomy_api/commit/59ab4fa2d356d3410353c3aa16028ae121bda7d0))
* use poetry for systemd unit ([#286](https://github.com/openfoodfacts/folksonomy_api/issues/286)) ([5804ff7](https://github.com/openfoodfacts/folksonomy_api/commit/5804ff7e0a8d51bca123d42d9333ec2a66a8e3a7))

## [1.2.0](https://github.com/openfoodfacts/folksonomy_api/compare/v1.1.0...v1.2.0) (2025-06-19)


### Features

* add Docker support for Folksonomy API ([#254](https://github.com/openfoodfacts/folksonomy_api/issues/254)) ([f67dd13](https://github.com/openfoodfacts/folksonomy_api/commit/f67dd13aeabdb86b900dd0fbab38651421027bb8))
* Add message for existing property in product tag API ([#248](https://github.com/openfoodfacts/folksonomy_api/issues/248)) ([5a6b6d1](https://github.com/openfoodfacts/folksonomy_api/commit/5a6b6d1ff5ccd4bb53d4a36d344f9986926b8fd3))
* Add pre-commit configuration for code quality checks ([#258](https://github.com/openfoodfacts/folksonomy_api/issues/258)) ([db07627](https://github.com/openfoodfacts/folksonomy_api/commit/db07627996bfc81ddbf93cf61e111be02fa64c53)), closes [#256](https://github.com/openfoodfacts/folksonomy_api/issues/256)
* Add response models (PUT/POST/DELETE endpoints untouched) ([#238](https://github.com/openfoodfacts/folksonomy_api/issues/238)) ([8e4d800](https://github.com/openfoodfacts/folksonomy_api/commit/8e4d800ea89fff575de226e7d0821f4d95e4f523))
* adds allow_origins URLs for local development ([#284](https://github.com/openfoodfacts/folksonomy_api/issues/284)) ([18ea2ee](https://github.com/openfoodfacts/folksonomy_api/commit/18ea2ee221bc415f7306b81d86b2df039ff59f6b))
* Adds logic to fetch specific keys for a product ([c3bc052](https://github.com/openfoodfacts/folksonomy_api/commit/c3bc05261cbd57c2fbdf5e5267f3082d49c6d5da))
* adds search query for /keys ([0798a27](https://github.com/openfoodfacts/folksonomy_api/commit/0798a27b78341148d12b8472a1e8c525f313d699))
* Adds type for /keys endpoint ([1ef42ff](https://github.com/openfoodfacts/folksonomy_api/commit/1ef42ffdd275b1d8e743fd93ddf641ab4e2209e5))
* Improve setup doc ([962dd32](https://github.com/openfoodfacts/folksonomy_api/commit/962dd326fd4cfb1348406383e6678c457543dbc7))
* Migrate dependency management to Poetry ([#247](https://github.com/openfoodfacts/folksonomy_api/issues/247)) ([45d881a](https://github.com/openfoodfacts/folksonomy_api/commit/45d881af3a6692412d9708ce5d644c6da658cf11))
* New route for values ([48cef31](https://github.com/openfoodfacts/folksonomy_api/commit/48cef3148c0e1d7ec22dedec4dce7860916583a4))


### Bug Fixes

* add newline at end of .github/labeler.yml ([b86b0df](https://github.com/openfoodfacts/folksonomy_api/commit/b86b0dfeb09843932435251eb39d40128892b37c))
* **ci:** skip workflow on forked repos ([#281](https://github.com/openfoodfacts/folksonomy_api/issues/281)) ([d2757f3](https://github.com/openfoodfacts/folksonomy_api/commit/d2757f352d3525fe963d4b7d10e72421b7318240))
* PUT API response does not send ValidationError when expected ([#235](https://github.com/openfoodfacts/folksonomy_api/issues/235)) ([7f3a589](https://github.com/openfoodfacts/folksonomy_api/commit/7f3a5891c73b9508d5b1dcfe0735b61cd20ad5ba))
* pytest error with connection leak ([#270](https://github.com/openfoodfacts/folksonomy_api/issues/270)) ([5c735f5](https://github.com/openfoodfacts/folksonomy_api/commit/5c735f550f3732571a8e5dd92b068db311b5346f))
* Returns a JSON response if desired result is not found ([#234](https://github.com/openfoodfacts/folksonomy_api/issues/234)) ([e83fb5b](https://github.com/openfoodfacts/folksonomy_api/commit/e83fb5bb5da06bc7766d4624b3b49ee63cb39ca6))
* updated labeler.yml file ([#279](https://github.com/openfoodfacts/folksonomy_api/issues/279)) ([77e27d0](https://github.com/openfoodfacts/folksonomy_api/commit/77e27d0edc750b417e525f29986c5cfd36e8b079))

## [1.1.0](https://github.com/openfoodfacts/folksonomy_api/compare/v1.0.1...v1.1.0) (2024-09-06)


### Features

* new auth to enable other instances auth ([#199](https://github.com/openfoodfacts/folksonomy_api/issues/199)) ([b6729d3](https://github.com/openfoodfacts/folksonomy_api/commit/b6729d3984e82005f6d3a04d96466c8a1f1959e3))


### Bug Fixes

* strip keys on CRUD operations ([#165](https://github.com/openfoodfacts/folksonomy_api/issues/165)) ([c0ee55b](https://github.com/openfoodfacts/folksonomy_api/commit/c0ee55b5a2d6527732dc8c0af09a5d86492fa923))
* strip values on insertion ([#167](https://github.com/openfoodfacts/folksonomy_api/issues/167)) ([fbc1194](https://github.com/openfoodfacts/folksonomy_api/commit/fbc1194699d3e38fa58dd69bec4d0eae76921dad))

## [1.0.1](https://github.com/openfoodfacts/folksonomy_api/compare/v1.0.0...v1.0.1) (2023-12-11)


### Bug Fixes

* fix db migration script ([a188613](https://github.com/openfoodfacts/folksonomy_api/commit/a1886131973f088bd3667baa4a4aa9978d6bd167))
* fix transaction handling + use async everywhere ([#148](https://github.com/openfoodfacts/folksonomy_api/issues/148)) ([36f5f27](https://github.com/openfoodfacts/folksonomy_api/commit/36f5f27c17d87de65560dcff077599e79cbecbaf))

## 1.0.0 (2023-04-12)


### Features

* add logging during runtime ([#112](https://github.com/openfoodfacts/folksonomy_api/issues/112)) ([dc2c5db](https://github.com/openfoodfacts/folksonomy_api/commit/dc2c5dbb3e6b31fa033285faf02e2e42f75d8e14))


### Bug Fixes

* changed barcode limit: to 24 digits ([#86](https://github.com/openfoodfacts/folksonomy_api/issues/86)) ([2f33a80](https://github.com/openfoodfacts/folksonomy_api/commit/2f33a80b627d2bd01811d2649e6c54b0b4451a62))
