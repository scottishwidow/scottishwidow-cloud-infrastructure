locals {
  floating_honeypot_names = toset([for number in range(2, var.honeypot_count + 1) : "honeypot-${number}"])
}
