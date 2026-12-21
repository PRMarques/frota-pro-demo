pipeline {
    agent any

    options {
        disableConcurrentBuilds()
        skipDefaultCheckout(true)
        timestamps()
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Environment') {
            steps {
                bat 'copy /Y .env.example .env'
                bat 'python -m venv .venv'
                bat '.venv\\Scripts\\python.exe -m pip install -r requirements.txt'
            }
        }

        stage('Infrastructure') {
            steps {
                bat 'docker compose up -d --wait'
            }
        }

        stage('Data Pipeline') {
            steps {
                bat '.venv\\Scripts\\python.exe -u demo/run_pipeline.py'
            }
        }

        stage('Idempotency Test') {
            steps {
                bat '.venv\\Scripts\\python.exe -m unittest discover -s tests -v'
            }
        }
    }

    post {
        always {
            bat 'docker compose down'
        }
        success {
            echo 'Pipeline and data quality tests passed.'
        }
        failure {
            echo 'Pipeline failed. Review execution logs.'
        }
    }
}
