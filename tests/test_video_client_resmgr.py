import json
from datetime import datetime
from unittest.mock import Mock, call

import pytest
import requests

from scripts.video_client import CanvasVideo, SJTUVideoClient, SubtitleItem, VideoInfo, VideoSession


CANVAS = "https://canvas.example.test"
VIDEO = "https://v.sjtu.edu.cn/jy-application-resourcemanage"
JWT = "synthetic-jwt"


def response(*, html="", payload=None, status=200, location=None):
    result = requests.Response()
    result.status_code = status
    result.encoding = "utf-8"
    result._content = (html if payload is None else json.dumps(payload)).encode("utf-8")
    if location is not None:
        result.headers["Location"] = location
    return result


@pytest.fixture
def video_client(monkeypatch):
    session = Mock(spec=requests.Session())
    session.cookies = {}
    monkeypatch.setattr("scripts.video_client.requests.Session", lambda: session)
    client = SJTUVideoClient("synthetic=fixture", base_url=CANVAS)
    return client, session


@pytest.fixture
def active_client(video_client):
    client, session = video_client
    client.video_session = VideoSession(canvas_course_id="8482", token=JWT, mode="resourcemanage")
    return client, session


def test_launch_resourcemanage_via_lti_adapter(video_client):
    client, session = video_client
    course = f"{CANVAS}/courses/1"
    tool = f"{course}/external_tools/2"
    oidc = "https://v.sjtu.edu.cn/jy-lti-adapter/oidc/login_initiations"
    launch = "https://v.sjtu.edu.cn/jy-lti-adapter/lti/launch"
    session.get.side_effect = [
        response(html='<div id="main"><a href="/courses/1/external_tools/2">课堂视频</a></div>'),
        response(html=f'<form action="{oidc}"><input name="login_hint" value="fixture"></form>'),
        response(payload={"data": {"canvasRecord": {"teachingClassId": 8482}}}),
    ]
    session.post.side_effect = [
        response(html=f'<form action="{launch}"><input name="id_token" value="synthetic-lti"></form>'),
        response(status=302, location=f"https://video.example.test/#/lms/launch?jwt_token={JWT}"),
    ]

    result = client.launch_video_platform(1)

    assert result == VideoSession(canvas_course_id="8482", token=JWT, mode="resourcemanage")
    assert client.video_session is result
    assert session.mock_calls == [
        call.get(course),
        call.get(tool, timeout=20),
        call.post(oidc, data={"login_hint": "fixture"}, allow_redirects=True, timeout=20),
        call.post(launch, data={"id_token": "synthetic-lti"}, allow_redirects=False, timeout=20),
        call.get(f"{VIDEO}/lms/launch-context", headers={"jwt-token": JWT}, timeout=20),
    ]


def test_list_resourcemanage_videos(active_client):
    client, session = active_client
    begin = datetime(2026, 10, 15, 14, 30)
    record = {"courId": 123, "weekNum": 6, "letiNumber": 2, "courBeginTime": int(begin.timestamp() * 1000)}
    session.post.return_value = response(payload={"data": {"records": [record]}})

    assert client.list_videos(1) == [
        CanvasVideo("123", "第6周 第2节 (2026-10-15 14:30)", "2026-10-15 14:30", record),
    ]
    assert session.mock_calls == [
        call.post(
            f"{VIDEO}/v1/course/ai/course/tecl/page",
            json={"teclId": 8482, "pageIndex": 1, "pageSize": 200},
            headers={"jwt-token": JWT},
            timeout=20,
        ),
    ]


def test_resourcemanage_video_info_uses_video_id_locally(active_client):
    client, session = active_client

    assert client.get_video_info("123") == VideoInfo(123, [], {"courId": 123})
    assert session.mock_calls == []


def test_get_resourcemanage_subtitles(active_client):
    client, session = active_client
    session.post.return_value = response(payload={"data": {"afterAssemblyList": [
        {"bg": "1200", "ed": "2600", "res": "示例字幕", "en": "Example", "zh": "示例字幕"},
        {"bg": 2600, "res": "下一行"},
        {"bg": 3000, "ed": 3500, "res": ""},
    ]}})

    assert client.get_subtitle(123) == [
        SubtitleItem(bg=1200, ed=2600, res="示例字幕", en="Example", zh="示例字幕"),
        SubtitleItem(bg=2600, ed=2600, res="下一行"),
    ]
    assert session.mock_calls == [
        call.post(
            f"{VIDEO}/v1/course/ai/translate/detail",
            json={"courseId": 123},
            headers={"jwt-token": JWT},
            timeout=20,
        ),
    ]
