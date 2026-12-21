export interface Project {
  id: string;
  name: string;
  description: string;
  longDescription: string;
  coverImage: string;
  techStack: string[];
  links: {
    github?: string;
    gitee?: string;
    live?: string;
    docs?: string;
  };
  featured?: boolean;
  status: "active" | "archived" | "developing";
  statusLabel: string;
}

export const projects: Project[] = [
  {
    id: "intern-pilot",
    name: "InternPilot 智能实习领航员",
    description: "面向大学生的 AI 实习求职平台，串联简历分析、岗位匹配、面试准备与投递管理。",
    longDescription:
      "支持简历上传解析、岗位 JD 匹配分析、AI 面试题生成、岗位推荐和投递记录管理，并提供 WebSocket 任务进度、RAG 岗位知识库及管理员后台。",
    coverImage: "",
    techStack: ["Java", "Spring Boot", "Vue 3", "MySQL", "Redis", "DeepSeek"],
    links: {
      github: "https://github.com/wan719/intern-pilot",
      live: "https://internpilot.com.cn/",
    },
    featured: true,
    status: "active",
    statusLabel: "持续开发",
  },
  {
    id: "campus-buddy-system",
    name: "校园搭子与活动管理系统",
    description: "面向高校场景的校园活动平台，支持活动发布、报名、评论、审核与信用管理。",
    longDescription:
      "基于 Spring Boot 的校园社交与活动管理项目，包含 JWT 认证、用户资料、活动发布与报名、评论评价、内容审核、信用记录和管理员后台。",
    coverImage: "",
    techStack: ["Java", "Spring Boot", "Spring Security", "MyBatis", "MySQL", "Redis"],
    links: {
      github: "https://github.com/wan719/campus_buddy_system",
    },
    featured: false,
    status: "active",
    statusLabel: "课程项目",
  },
  {
    id: "gesture-virtual-objects",
    name: "手势控制虚拟机械狗",
    description: "用摄像头识别手势，通过 UDP 驱动 Unity 中的虚拟机械狗动作。",
    longDescription:
      "基于 MediaPipe Hands 识别五类手势，经过稳定帧确认和动作平滑后通过 UDP 发送控制指令；FastAPI 与 WebSocket 用于实时状态展示。",
    coverImage: "",
    techStack: ["Python", "MediaPipe", "Unity", "FastAPI", "WebSocket", "UDP"],
    links: {
      github: "https://github.com/wan719/Gesture-Based-Manipulation-of-Virtual-Objects",
    },
    featured: false,
    status: "active",
    statusLabel: "课程项目",
  },
];
