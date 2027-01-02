variable "network_name" {
  description = "Name of the Honeynet network the Sensor is attached to"
  type        = string
  default     = "honeynet"
}

variable "ssh_key_name" {
  description = "Name of the Honeynet SSH key installed for the admin user"
  type        = string
  default     = "honeynet"
}

variable "sensor_log_volume_name" {
  description = "Name of the Log Volume"
  type        = string
  default     = "sensor-logs"
}

variable "sensor_log_volume_size" {
  description = "Size of the Log Volume in GB"
  type        = number
  default     = 50
}

variable "admin_cidrs" {
  description = "CIDRs allowed to reach the Sensor on admin SSH"
  type        = list(string)

  validation {
    condition     = length(var.admin_cidrs) > 0
    error_message = "admin_cidrs must contain at least one CIDR."
  }
}

variable "admin_ssh_port" {
  description = "Port of the real SSH server on the Sensor. Port 22 is kept free for the SSH honeypot"
  type        = number
  default     = 2222
}

variable "honeypot_1_host_number" {
  description = "Host number of honeypot-1 in the Honeynet network. honeypot-N gets the host number N - 1 above it. The honeynet stack sets it for the sensor and honeypots roots"
  type        = number

  validation {
    condition     = var.honeypot_1_host_number > 2 && floor(var.honeypot_1_host_number) == var.honeypot_1_host_number
    error_message = "honeypot_1_host_number must be a whole number above 2. The network gateway has host number 1 and the Sensor has host number 2."
  }
}

variable "honeypot_count" {
  description = "Number of Honeypots that the Sensor forwards to. The honeynet stack sets it for the bootstrap, sensor and honeypots roots"
  type        = number
  default     = 1

  validation {
    condition     = var.honeypot_count >= 1 && floor(var.honeypot_count) == var.honeypot_count
    error_message = "honeypot_count must be a whole number of 1 or more."
  }
}

variable "honeypot_tcp_ports" {
  description = "TCP ports that the Sensor accepts from anywhere and forwards to each Honeypot"
  type        = list(number)
  default     = [21, 22, 23, 80, 445, 1433, 3306]
}

variable "honeypot_port_redirects" {
  description = "Public TCP ports that the Sensor forwards to another port on each Honeypot. Cowrie and OpenCanary bind no privileged port, so port 22 stays free for the Honeypot's own SSH server"
  type        = map(number)
  default = {
    21 = 2121
    22 = 2222
    23 = 2223
    80 = 8080
  }

  validation {
    condition     = alltrue([for public_port in keys(var.honeypot_port_redirects) : can(tonumber(public_port))])
    error_message = "Every key of honeypot_port_redirects must be a port number."
  }
}

variable "proxy_port" {
  description = "Port of the allowlist proxy on the Sensor. Only the Honeynet network can reach it"
  type        = number
  default     = 3128
}

variable "collector_port" {
  description = "TCP port of the Vector collector on the Sensor. The Honeypots send Session Evidence to it. The honeynet stack sets it for the sensor and honeypots roots. Only the Honeynet network can reach it"
  type        = number
  default     = 6000
}

variable "sinkhole_ports" {
  description = "Ports of the Sinkhole on the Sensor private IP. The Sensor sends new Honeypot connections to HTTP, HTTPS, DNS, TFTP and FTP outside the Honeynet to them. A passive FTP client connects to ftp_data, so the Sensor redirects that same port. Only the Honeynet network can reach them"
  type = object({
    http     = number
    https    = number
    dns      = number
    tftp     = number
    ftp      = number
    ftp_data = number
  })
  default = {
    http     = 10080
    https    = 10443
    dns      = 10053
    tftp     = 10069
    ftp      = 10021
    ftp_data = 10020
  }
}

variable "sensor_ipv4_name" {
  description = "Name of the Sensor primary IPv4 that the bootstrap root owns"
  type        = string
  default     = "sensor-ipv4"
}

variable "location" {
  description = "Hetzner location of the Sensor"
  type        = string
  default     = "fsn1"
}

variable "sensor_server_type" {
  description = "Hetzner server type of the Sensor"
  type        = string
  default     = "cx23"
}

variable "sensor_image" {
  description = "Image the Sensor is created from"
  type        = string
  default     = "ubuntu-24.04"
}

variable "sensor_private_ip" {
  description = "Fixed private IP of the Sensor. Must match the default route target of the network"
  type        = string
  default     = "10.20.0.2"
}

variable "labels" {
  description = "Labels applied to all Sensor resources"
  type        = map(string)
  default = {
    env        = "honeynet"
    management = "terraform"
  }
}
