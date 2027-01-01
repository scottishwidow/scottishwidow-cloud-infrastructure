variable "name" {
  description = "Name of the Floating IPv4"
  type        = string
}

variable "location" {
  description = "Hetzner home location of the Floating IPv4. Must match the location of the server that gets it"
  type        = string
}

variable "delete_protection" {
  description = "Stop Hetzner and Terraform from deleting the Floating IPv4"
  type        = bool
  default     = true
}

variable "labels" {
  description = "Labels applied to the Floating IPv4"
  type        = map(string)
  default     = {}
}
