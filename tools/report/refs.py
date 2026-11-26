# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ac40ba6bfe41cb4ac604
"""References for the project report, IEEE style. Each entry was checked against the publisher, arXiv
or the official page (see docs/project_report/references.md for the locator used for each one).
They are numbered in the order they are first cited (tools/report/docx_engine.py)."""

REFS = {
    "yannakakis2018": "G. N. Yannakakis and J. Togelius, *Artificial Intelligence and Games*. Cham, Switzerland: "
                      "Springer, 2018, doi: 10.1007/978-3-319-63519-4.",
    "hunicke2005": "R. Hunicke, \"The case for dynamic difficulty adjustment in games,\" in *Proc. ACM SIGCHI Int. Conf. "
                   "Advances in Computer Entertainment Technology (ACE)*, Valencia, Spain, 2005, pp. 429-433, "
                   "doi: 10.1145/1178477.1178573.",
    "csik1990": "M. Csikszentmihalyi, *Flow: The Psychology of Optimal Experience*. New York, NY, USA: Harper & Row, 1990.",
    "booth2009": "M. Booth, \"The AI systems of Left 4 Dead,\" Valve Corporation, 2009. [Online]. Available: "
                 "https://cdn.cloudflare.steamstatic.com/apps/valve/2009/ai_systems_of_l4d_mike_booth.pdf",
    "isla2005": "D. Isla, \"Handling complexity in the Halo 2 AI,\" presented at the Game Developers Conf. (GDC), "
                "San Francisco, CA, USA, 2005. [Online]. Available: https://www.gamedeveloper.com/programming/"
                "gdc-2005-proceeding-handling-complexity-in-the-i-halo-2-i-ai",
    "orkin2006": "J. Orkin, \"Three states and a plan: The A.I. of F.E.A.R.,\" presented at the Game Developers Conf. "
                 "(GDC), San Jose, CA, USA, 2006.",
    "auer2002": "P. Auer, N. Cesa-Bianchi, and P. Fischer, \"Finite-time analysis of the multiarmed bandit problem,\" "
                "*Machine Learning*, vol. 47, no. 2-3, pp. 235-256, 2002, doi: 10.1023/A:1013689704352.",
    "li2010": "L. Li, W. Chu, J. Langford, and R. E. Schapire, \"A contextual-bandit approach to personalized news "
              "article recommendation,\" in *Proc. 19th Int. Conf. World Wide Web (WWW)*, Raleigh, NC, USA, 2010, "
              "pp. 661-670, doi: 10.1145/1772690.1772758.",
    "chu2011": "W. Chu, L. Li, L. Reyzin, and R. E. Schapire, \"Contextual bandits with linear payoff functions,\" in "
               "*Proc. 14th Int. Conf. Artificial Intelligence and Statistics (AISTATS)*, ser. PMLR, vol. 15, 2011, "
               "pp. 208-214.",
    "russac2019": "Y. Russac, C. Vernade, and O. Cappe, \"Weighted linear bandits for non-stationary environments,\" "
                  "in *Advances in Neural Information Processing Systems 32 (NeurIPS)*, 2019, arXiv:1909.09146.",
    "swaminathan2015": "A. Swaminathan and T. Joachims, \"The self-normalized estimator for counterfactual learning,\" in "
                       "*Advances in Neural Information Processing Systems 28 (NeurIPS)*, 2015.",
    "yao2023": "S. Yao, J. Zhao, D. Yu, N. Du, I. Shafran, K. Narasimhan, and Y. Cao, \"ReAct: Synergizing reasoning "
               "and acting in language models,\" in *Proc. Int. Conf. Learning Representations (ICLR)*, 2023, "
               "arXiv:2210.03629.",
    "shinn2023": "N. Shinn, F. Cassano, A. Gopinath, K. Narasimhan, and S. Yao, \"Reflexion: Language agents with "
                 "verbal reinforcement learning,\" in *Advances in Neural Information Processing Systems 36 (NeurIPS)*, "
                 "2023, arXiv:2303.11366.",
    "wang2023": "G. Wang, Y. Xie, Y. Jiang, A. Mandlekar, C. Xiao, Y. Zhu, L. Fan, and A. Anandkumar, \"Voyager: An "
                "open-ended embodied agent with large language models,\" arXiv:2305.16291, 2023.",
    "park2023": "J. S. Park, J. O'Brien, C. J. Cai, M. R. Morris, P. Liang, and M. S. Bernstein, \"Generative agents: "
                "Interactive simulacra of human behavior,\" in *Proc. 36th Annu. ACM Symp. User Interface Software and "
                "Technology (UIST)*, 2023, doi: 10.1145/3586183.3606763.",
    "ahn2022": "M. Ahn *et al.*, \"Do as I can, not as I say: Grounding language in robotic affordances,\" in *Proc. "
               "Conf. Robot Learning (CoRL)*, ser. PMLR, vol. 205, 2022, arXiv:2204.01691.",
    "liang2023": "J. Liang, W. Huang, F. Xia, P. Xu, K. Hausman, B. Ichter, P. Florence, and A. Zeng, \"Code as "
                 "policies: Language model programs for embodied control,\" arXiv:2209.07753, 2022.",
    "lumine2025": "W. Tan *et al.*, \"Lumine: An open recipe for building generalist agents in 3D open worlds,\" "
                  "arXiv:2511.08892, 2025.",
    "gametars2025": "Z. Wang *et al.*, \"Game-TARS: Pretrained foundation models for scalable generalist multimodal "
                    "game agents,\" arXiv:2510.23691, 2025.",
    "specact2025": "\"Speculative actions: A lossless framework for faster agentic systems,\" arXiv:2510.04371, 2025.",
    "bernier2001": "Y. W. Bernier, \"Latency compensating methods in client/server in-game protocol design and "
                   "optimization,\" presented at the Game Developers Conf. (GDC), 2001.",
    "qwen2024": "Qwen Team, \"Qwen2.5 technical report,\" arXiv:2412.15115, 2024.",
    "llamacpp": "ggml-org, \"llama.cpp: LLM inference in C/C++,\" GitHub repository (see grammars/README.md for GBNF). "
                "[Online]. Available: https://github.com/ggml-org/llama.cpp",
    "godotnav": "Godot Engine contributors, \"Using navigation meshes,\" *Godot Engine Documentation*. [Online]. "
                "Available: https://docs.godotengine.org/en/latest/tutorials/navigation/"
                "navigation_using_navigationmeshes.html",
    "colyseus": "Colyseus, \"Rooms\" and \"State synchronization,\" *Colyseus Documentation*. [Online]. Available: "
                "https://docs.colyseus.io/room",
    "rfc6455": "I. Fette and A. Melnikov, \"The WebSocket protocol,\" IETF, RFC 6455, Dec. 2011, "
               "doi: 10.17487/RFC6455.",
    "hart1968": "P. E. Hart, N. J. Nilsson, and B. Raphael, \"A formal basis for the heuristic determination of minimum "
                "cost paths,\" *IEEE Trans. Systems Science and Cybernetics*, vol. SSC-4, no. 2, pp. 100-107, 1968.",
    "holm1979": "S. Holm, \"A simple sequentially rejective multiple test procedure,\" *Scandinavian Journal of "
                "Statistics*, vol. 6, no. 2, pp. 65-70, 1979.",
    "cohen1997": "D. M. Cohen, S. R. Dalal, M. L. Fredman, and G. C. Patton, \"The AETG system: An approach to testing "
                 "based on combinatorial design,\" *IEEE Trans. Software Engineering*, vol. 23, no. 7, pp. 437-444, 1997.",
    "efron1993": "B. Efron and R. J. Tibshirani, *An Introduction to the Bootstrap*. New York, NY, USA: Chapman & Hall, "
                 "1993.",
    "cormack2009": "G. V. Cormack, C. L. A. Clarke, and S. Buettcher, \"Reciprocal rank fusion outperforms Condorcet and "
                   "individual rank learning methods,\" in *Proc. 32nd Int. ACM SIGIR Conf. Research and Development in "
                   "Information Retrieval*, Boston, MA, USA, 2009, pp. 758-759, doi: 10.1145/1571941.1572114.",
    "ross2011": "S. Ross, G. J. Gordon, and J. A. Bagnell, \"A reduction of imitation learning and structured prediction "
                "to no-regret online learning,\" in *Proc. 14th Int. Conf. Artificial Intelligence and Statistics "
                "(AISTATS)*, ser. PMLR, vol. 15, 2011, arXiv:1011.0686.",
    "haarnoja2018": "T. Haarnoja, A. Zhou, P. Abbeel, and S. Levine, \"Soft actor-critic: Off-policy maximum entropy deep "
                    "reinforcement learning with a stochastic actor,\" in *Proc. 35th Int. Conf. Machine Learning "
                    "(ICML)*, ser. PMLR, vol. 80, 2018, pp. 1861-1870.",
    "christodoulou2019": "P. Christodoulou, \"Soft actor-critic for discrete action settings,\" arXiv:1910.07207, 2019.",
    "shao2024": "Z. Shao *et al.*, \"DeepSeekMath: Pushing the limits of mathematical reasoning in open language "
                "models,\" arXiv:2402.03300, 2024.",
    "googleterms": "Google, \"Google APIs Terms of Service.\" [Online]. Available: https://developers.google.com/terms",
    "geminiterms": "Google, \"Gemini API Additional Terms of Service.\" [Online]. Available: "
                   "https://ai.google.dev/gemini-api/terms",
    "geminicache": "Google, \"Context caching,\" *Gemini API Documentation*. [Online]. Available: "
                   "https://ai.google.dev/gemini-api/docs/caching",
    "openrouterlimits": "OpenRouter, \"OpenRouter rate limits: What you need to know.\" [Online]. Available: "
                        "https://openrouter.zendesk.com/hc/en-us/articles/39501163636379",
    "fastapi": "S. Ramirez, \"FastAPI.\" [Online]. Available: https://fastapi.tiangolo.com",
    "polyhaven": "Poly Haven, \"License (CC0).\" [Online]. Available: https://polyhaven.com/license",
}

# Where each reference can be checked (entries that print a DOI, arXiv id or URL use that) and the claim
# it supports in the report. Written to docs/project_report/references.md by build_report.py.
LOCATORS = {
    "orkin2006": "GDC 2006 talk; slides and paper distributed by the author (search: Orkin \"Three States and a Plan\")",
    "chu2011": "https://proceedings.mlr.press/v15/chu11a.html",
    "swaminathan2015": "NeurIPS 2015 proceedings, papers.nips.cc (title search)",
    "bernier2001": "GDC 2001; reproduced on the Valve Developer Community wiki (\"Latency Compensating Methods\")",
    "csik1990": "book; ISBN of the Harper & Row 1990 edition",
    "efron1993": "book; Chapman & Hall/CRC Monographs on Statistics and Applied Probability 57",
    "holm1979": "Scandinavian Journal of Statistics 6(2), JSTOR",
    "hart1968": "IEEE Trans. SSC 4(2), IEEE Xplore (title search)",
    "cohen1997": "IEEE Trans. Software Engineering 23(7), IEEE Xplore (title search)",
    "ross2011": "https://proceedings.mlr.press/v15/ross11a.html",
    "haarnoja2018": "https://proceedings.mlr.press/v80/haarnoja18b.html",
}

SUPPORTS = {
    "yannakakis2018": "survey of game AI; deep RL agents in Table 2.1",
    "hunicke2005": "DDA should not be noticed; rubber-banding",
    "csik1990": "flow: challenge matched to skill",
    "booth2009": "Left 4 Dead AI Director",
    "isla2005": "Halo 2 behaviour trees",
    "orkin2006": "F.E.A.R. goal-oriented action planning",
    "auer2002": "UCB1 and logarithmic regret",
    "li2010": "LinUCB (disjoint model)",
    "chu2011": "regret analysis of linear-payoff contextual bandits",
    "russac2019": "discounted (weighted) linear bandits for drifting players",
    "swaminathan2015": "IPS and SNIPS off-policy estimators",
    "yao2023": "ReAct",
    "shinn2023": "Reflexion",
    "wang2023": "Voyager",
    "park2023": "Generative Agents",
    "ahn2022": "SayCan",
    "liang2023": "Code as Policies",
    "lumine2025": "real-time keyboard-mouse VLM agent (5 Hz perception)",
    "gametars2025": "generalist game agent with native keyboard-mouse actions",
    "specact2025": "speculative actions for agents; lossless only with reversible actions",
    "bernier2001": "client prediction and lag compensation",
    "qwen2024": "the Qwen2.5 models used",
    "llamacpp": "llama.cpp: prompt-prefix KV reuse and GBNF grammars",
    "godotnav": "Godot navigation meshes",
    "colyseus": "Colyseus rooms and relay",
    "rfc6455": "WebSocket protocol",
    "hart1968": "A* search (bot movement factor)",
    "holm1979": "Holm correction",
    "cohen1997": "pairwise covering arrays for screening",
    "efron1993": "bootstrap confidence intervals",
    "cormack2009": "reciprocal rank fusion",
    "ross2011": "DAgger imitation learning (future work)",
    "haarnoja2018": "soft actor-critic (future work, rejected for judging LLM answers)",
    "christodoulou2019": "discrete-action SAC",
    "shao2024": "GRPO (future fine-tuning)",
    "googleterms": "Section 2(d) API Limitations: no circumventing limits (key pooling rejected)",
    "geminiterms": "Gemini outputs may not be used to develop competing models",
    "geminicache": "provider-side prompt caching",
    "openrouterlimits": "free-tier limits of 20 requests/min and 50/day",
    "fastapi": "the AI service framework",
    "polyhaven": "CC0 licence of Poly Haven assets",
}
