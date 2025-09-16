#!/usr/bin/env python
import sys
import warnings

from datetime import datetime

from job_hunter.crew import JobHunter

import os
from dotenv import load_dotenv

warnings.filterwarnings("ignore", category=SyntaxWarning, module="pysbd")

# This main file is intended to be a way for you to run your
# crew locally, so refrain from adding unnecessary logic into this file.
# Replace with inputs you want to test with, it will automatically
# interpolate any tasks and agents information

def run():
    load_dotenv()  # keep if you already load env elsewhere; harmless if duplicated
    inputs = {
        "query": os.getenv("JOB_QUERY", "Security Engineer"),
        "location": os.getenv("JOB_LOCATION", "remote"),
        # you can add JOB_MAX_RESULTS if you want to cap results; default is 50 in the tool
    }
    return JobHunter().crew().kickoff(inputs=inputs)


def train():
    """
    Train the crew for a given number of iterations.
    """
    inputs = {
        "topic": "American Job Market",
        'current_year': str(datetime.now().year)
    }
    try:
        JobHunter().crew().train(n_iterations=int(sys.argv[1]), filename=sys.argv[2], inputs=inputs)

    except Exception as e:
        raise Exception(f"An error occurred while training the crew: {e}")

def replay():
    """
    Replay the crew execution from a specific task.
    """
    try:
        JobHunter().crew().replay(task_id=sys.argv[1])

    except Exception as e:
        raise Exception(f"An error occurred while replaying the crew: {e}")

def test():
    """
    Test the crew execution and returns the results.
    """
    inputs = {
        "topic": "American Job Market",
        "current_year": str(datetime.now().year)
    }
    
    try:
        JobHunter().crew().test(n_iterations=int(sys.argv[1]), eval_llm=sys.argv[2], inputs=inputs)

    except Exception as e:
        raise Exception(f"An error occurred while testing the crew: {e}")
