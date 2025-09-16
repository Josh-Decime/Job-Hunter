# -------- imports --------
from __future__ import annotations

from typing import List
from crewai.project import CrewBase, agent, crew, task
from crewai import Agent, Task, Crew, Process

# Tools
from src_job_hunter.tools.custom_tool import JobSearchTool, ReportWriterTool


# -------- Crew Definition --------
@CrewBase
class JobHunter:
    """JobHunter crew"""

    agents: List[Agent]
    tasks: List[Task]

    # -------- Agents --------
    @agent
    def researcher(self) -> Agent:
        # NOTE: config comes from src_job_hunter/config/agents.yaml
        return Agent(
            config=self.agents_config["researcher"],
            verbose=True,
            tools=[JobSearchTool()],  # expose the search tool to the researcher
        )

    @agent
    def reporting_analyst(self) -> Agent:
        return Agent(
            config=self.agents_config["reporting_analyst"],
            verbose=True,
            tools=[ReportWriterTool()],  # reporting agent writes files
        )

    # -------- Tasks --------
    @task
    def research_task(self) -> Task:
        # NOTE: config comes from src_job_hunter/config/tasks.yaml
        return Task(config=self.tasks_config["research_task"])

    @task
    def reporting_task(self) -> Task:
        return Task(config=self.tasks_config["reporting_task"])

    # -------- Crew (sequence) --------
    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
