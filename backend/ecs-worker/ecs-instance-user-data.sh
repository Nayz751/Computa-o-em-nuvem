#!/bin/bash
# User data da EC2 do cluster ECS (AMI ECS-optimized): registra a instância no cluster tracemark-cluster.
echo "ECS_CLUSTER=tracemark-cluster" >> /etc/ecs/ecs.config
