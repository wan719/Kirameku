"""首次使用项目管理时导入的个人项目。"""

import json

from app.models import Project


def default_projects() -> list[Project]:
    entries = [
        {
            "name": "InternPilot 智能实习领航员",
            "slug": "intern-pilot",
            "description": "面向大学生的 AI 实习求职平台，串联简历分析、岗位匹配、面试准备与投递管理。",
            "long_description": "支持简历上传解析、岗位 JD 匹配分析、AI 面试题生成、岗位推荐和投递记录管理，并提供 WebSocket 任务进度、RAG 岗位知识库及管理员后台。",
            "tech_stack": ["Java", "Spring Boot", "Vue 3", "MySQL", "Redis", "DeepSeek"],
            "link_github": "https://github.com/wan719/intern-pilot",
            "link_live": "https://internpilot.com.cn/",
            "is_featured": True,
            "status_label": "持续开发",
        },
        {
            "name": "校园搭子与活动管理系统",
            "slug": "campus-buddy-system",
            "description": "面向高校场景的校园活动平台，支持活动发布、报名、评论、审核与信用管理。",
            "long_description": "基于 Spring Boot 的校园社交与活动管理项目，包含 JWT 认证、用户资料、活动发布与报名、评论评价、内容审核、信用记录和管理员后台。",
            "tech_stack": ["Java", "Spring Boot", "Spring Security", "MyBatis", "MySQL", "Redis"],
            "link_github": "https://github.com/wan719/campus_buddy_system",
            "status_label": "课程项目",
        },
        {
            "name": "手势控制虚拟机械狗",
            "slug": "gesture-virtual-objects",
            "description": "用摄像头识别手势，通过 UDP 驱动 Unity 中的虚拟机械狗动作。",
            "long_description": "基于 MediaPipe Hands 识别五类手势，经过稳定帧确认和动作平滑后通过 UDP 发送控制指令；FastAPI 与 WebSocket 用于实时状态展示。",
            "tech_stack": ["Python", "MediaPipe", "Unity", "FastAPI", "WebSocket", "UDP"],
            "link_github": "https://github.com/wan719/Gesture-Based-Manipulation-of-Virtual-Objects",
            "status_label": "课程项目",
        },
    ]
    return [
        Project(
            **{key: value for key, value in entry.items() if key != "tech_stack"},
            tech_stack=json.dumps(entry["tech_stack"], ensure_ascii=False),
            status="active",
            sort=index,
        )
        for index, entry in enumerate(entries)
    ]
