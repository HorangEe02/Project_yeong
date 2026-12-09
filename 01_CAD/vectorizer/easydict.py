# 모델 코드(deepencoder.py)가 `from easydict import EasyDict`를 부르므로 같은 이름으로 둔 작은 모듈이다.
# 같은 이름의 PyPI 패키지는 LGPL-3.0-only라 워커 환경에 설치하지 않는다(사용자가 2026-12-08에 정했다).
# `python vectorize.py`로 돌면 이 폴더가 sys.path 맨 앞이라 이 파일이 먼저 불린다. 모델 코드가 쓰는 만큼만 갖춘다.


class EasyDict(dict):
    """키를 속성으로 읽고 쓰는 dict. 안쪽 dict·list는 바꾸지 않는다."""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name) from None

    def __setattr__(self, name, value):
        self[name] = value
