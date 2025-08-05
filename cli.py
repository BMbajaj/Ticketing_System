import typer
import requests
import json
import os
from typing import Optional
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich import print as rprint

# Initialize typer app
app = typer.Typer(help="Ticketing System CLI")
console = Console()

# Get API URL from environment or use default
API_URL = os.environ.get("TICKETING_API_URL", "http://localhost:8000")
CONFIG_DIR = os.path.expanduser("~/.ticketing")
TOKEN_FILE = os.path.join(CONFIG_DIR, "token.json")

def save_token(token_data):
    """Save auth token to file"""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(TOKEN_FILE, "w") as f:
        json.dump(token_data, f)

def load_token():
    """Load auth token from file"""
    try:
        with open(TOKEN_FILE, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        typer.echo("Not logged in. Please run 'login' command first")
        raise typer.Exit(1)

def get_headers():
    """Get headers with auth token"""
    token_data = load_token()
    return {"Authorization": f"Bearer {token_data['access_token']}"}

@app.command("register")
def register_user(
    email: str = typer.Option(..., prompt=True),
    name: str = typer.Option(..., prompt=True),
    password: str = typer.Option(..., prompt=True, hide_input=False),
    confirm_password: str = typer.Option(..., prompt=True, hide_input=False)
):
    """Register a new user account"""
    if password != confirm_password:
        typer.echo("Passwords don't match")
        raise typer.Exit(1)
        
    try:
        data = {
            "email": email,
            "name": name,
            "password": password
        }
        
        response = requests.post(
            f"{API_URL}/auth/register",
            json=data
        )
        response.raise_for_status()
        
        user = response.json()
        typer.echo(f"User registered successfully: {user['name']} ({user['email']})")
        typer.echo("You can now log in with 'python cli.py login'")
        
    except requests.exceptions.RequestException as e:
        typer.echo(f"Registration failed: {e}")
        if hasattr(e, 'response') and e.response is not None:
            try:
                error_detail = e.response.json()
                typer.echo(f"Error details: {error_detail.get('detail', 'Unknown error')}")
            except:
                typer.echo(f"Status code: {e.response.status_code}")
        raise typer.Exit(1)



@app.command("login")
def login(email: str = typer.Option(..., prompt=True),
          password: str = typer.Option(..., prompt=True, hide_input=False)):
    """Log in to the ticketing system"""
    try:
        response = requests.post(
            f"{API_URL}/auth/login",
            data={"username": email, "password": password}
        )
        response.raise_for_status()
        save_token(response.json())
        typer.echo("Login successful!")
    except requests.exceptions.RequestException as e:
        typer.echo(f"Login failed: {e}")
        raise typer.Exit(1)

from datetime import datetime

@app.command("tickets")
def list_tickets(
    status: Optional[str] = typer.Option(None, help="Filter by status"),
    priority: Optional[str] = typer.Option(None, help="Filter by priority"),
    category: Optional[str] = typer.Option(None, help="Filter by category"),
):
    """List tickets with optional filtering"""
    try:
        params = {}
        if status:
            params["status"] = status
        if priority:
            params["priority"] = priority
        if category:
            params["category"] = category
            
        response = requests.get(
            f"{API_URL}/tickets/", 
            headers=get_headers(),
            params=params
        )
        response.raise_for_status()
        
        tickets = response.json()
        
        table = Table(title="Tickets")
        table.add_column("ID", style="dim")
        table.add_column("Title")
        table.add_column("Status", style="bold")
        table.add_column("Priority")
        table.add_column("Category")
        table.add_column("Created At")
        table.add_column("SLA Hours", justify="right")
        table.add_column("SLA Status", style="bold")

        for ticket in tickets:
            created_at_raw = ticket.get("created_at", "")
            # Parse and format the datetime
            try:
                if isinstance(created_at_raw, str):
                    created_at_dt = datetime.fromisoformat(created_at_raw.replace("Z", "+00:00"))
                    created_at = created_at_dt.strftime("%Y-%m-%d %H:%M")
                else:
                    created_at = str(created_at_raw)
            except Exception:
                created_at = str(created_at_raw)

            table.add_row(
                ticket.get("_id", ""),
                ticket.get("title", ""),
                ticket.get("status", ""),
                ticket.get("priority", ""),
                ticket.get("category", ""),
                created_at,
                str(ticket.get("sla_hours", "")),
                ticket.get("sla_status", "")
            )
        
        console.print(table)
        
    except requests.exceptions.RequestException as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1)


@app.command("ticket")
def get_ticket(ticket_id: str):
    """Get details of a specific ticket"""
    try:
        response = requests.get(
            f"{API_URL}/tickets/{ticket_id}",
            headers=get_headers()
        )
        response.raise_for_status()
        
        ticket = response.json()
        
        # Display ticket details
        console.print(Panel.fit(
            f"[bold]Title:[/bold] {ticket['title']}\n"
            f"[bold]Status:[/bold] {ticket['status']}\n"
            f"[bold]Priority:[/bold] {ticket['priority']}\n"
            f"[bold]Category:[/bold] {ticket['category']}\n"
            f"[bold]Created:[/bold] {ticket['created_at']}\n\n"
            f"[bold]Description:[/bold]\n{ticket['description']}",
            title=f"Ticket {ticket_id}"
        ))
        
        # Display comments
        if ticket["comments"]:
            comment_table = Table(title="Comments")
            comment_table.add_column("Created By")
            comment_table.add_column("Date")
            comment_table.add_column("Content")
            comment_table.add_column("Internal", justify="center")
            
            for comment in ticket["comments"]:
                comment_table.add_row(
                    comment["created_by"],
                    comment["created_at"],
                    comment["content"],
                    "✓" if comment.get("is_internal", False) else ""
                )
            
            console.print(comment_table)
        
    except requests.exceptions.RequestException as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1)

@app.command("create-ticket")
def create_ticket(
    title: str = typer.Option(..., prompt=True),
    description: str = typer.Option(..., prompt=True),
    category: str = typer.Option(..., prompt=True),
    priority: str = typer.Option("medium", prompt=True),
    sla_hours: float = typer.Option(24, prompt="SLA hours (deadline)", help="SLA hours for this ticket")
):
    """Create a new ticket"""
    try:
        data = {
            "title": title,
            "description": description,
            "category": category,
            "priority": priority,
            "sla_hours": sla_hours
        }
        response = requests.post(
            f"{API_URL}/tickets/",
            json=data,
            headers=get_headers()
        )
        response.raise_for_status()
        ticket = response.json()
        typer.echo(f"Ticket created successfully with ID: {ticket['_id']}")
    except requests.exceptions.RequestException as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1)

@app.command("add-comment")
def add_comment(
    ticket_id: str,
    content: str = typer.Option(..., prompt=True),
    internal: bool = typer.Option(False, help="Mark as internal note")
):
    """Add a comment to a ticket"""
    try:
        data = {
            "content": content,
            "is_internal": internal
        }
        
        response = requests.post(
            f"{API_URL}/tickets/{ticket_id}/comments",
            json=data,
            headers=get_headers()
        )
        response.raise_for_status()
        
        typer.echo("Comment added successfully")
        
    except requests.exceptions.RequestException as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1)

@app.command("update-ticket")
def update_ticket(
    ticket_id: str,
    title: Optional[str] = None,
    description: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    category: Optional[str] = None,
    sla_hours: Optional[float] = typer.Option(None, help="Update SLA hours for this ticket")
):
    """Update a ticket"""
    try:
        data = {}
        if title:
            data["title"] = title
        if description:
            data["description"] = description
        if status:
            data["status"] = status
        if priority:
            data["priority"] = priority
        if category:
            data["category"] = category
        if sla_hours is not None:
            data["sla_hours"] = sla_hours

        if not data:
            typer.echo("No updates specified")
            return

        response = requests.put(
            f"{API_URL}/tickets/{ticket_id}",
            json=data,
            headers=get_headers()
        )
        response.raise_for_status()

        typer.echo("Ticket updated successfully")

    except requests.exceptions.RequestException as e:
        typer.echo(f"Error: {e}")       
        raise typer.Exit(1)

@app.command("delete-ticket")
def delete_ticket(ticket_id: str):
    """Delete a ticket by ID"""
    try:
        response = requests.delete(
            f"{API_URL}/tickets/{ticket_id}",
            headers=get_headers()
        )
        if response.status_code == 204:
            typer.echo("Ticket deleted successfully.")
        else:
            typer.echo(f"Failed to delete ticket: {response.text}")
    except requests.exceptions.RequestException as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1)

@app.command("stats")
def get_stats():
    """Get ticket statistics"""
    try:
        response = requests.get(
            f"{API_URL}/tickets/stats",
            headers=get_headers()
        )
        response.raise_for_status()
        stats = response.json()

        # Display status breakdown by creator
        if "by_status_and_creator" in stats:
            table = Table(title="Tickets by Status and Creator")
            table.add_column("Status")
            table.add_column("Creator Name")
            table.add_column("Creator ID")
            table.add_column("Count")
            for item in stats["by_status_and_creator"]:
                table.add_row(
                    item["status"],
                    item["creator_name"],
                    item["creator_id"],
                    str(item["count"])
                )
            console.print(table)
        else:
            typer.echo("No stats available.")
    except requests.exceptions.RequestException as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1)


@app.command("users")
def list_users():
    """List all users (admin only)"""
    try:
        response = requests.get(
            f"{API_URL}/users/",
            headers=get_headers()
        )
        response.raise_for_status()
        
        users = response.json()
        
        # Create a table for display
        table = Table(title="Users")
        table.add_column("ID", style="dim")
        table.add_column("Name")
        table.add_column("Email")
        table.add_column("Role", style="bold")
        
        for user in users:
            table.add_row(
                user["_id"],
                user["name"],
                user["email"],
                user["role"]
            )
        
        console.print(table)
        
    except requests.exceptions.RequestException as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1)

@app.command("me")
def current_user():
    """Get your user profile"""
    try:
        response = requests.get(
            f"{API_URL}/users/me",
            headers=get_headers()
        )
        response.raise_for_status()
        
        user = response.json()
        
        console.print(Panel.fit(
            f"[bold]Name:[/bold] {user['name']}\n"
            f"[bold]Email:[/bold] {user['email']}\n"
            f"[bold]Role:[/bold] {user['role']}\n"
            f"[bold]ID:[/bold] {user['_id']}\n"
            f"[bold]Created:[/bold] {user['created_at']}",
            title="Your Profile"
        ))
        
    except requests.exceptions.RequestException as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1)

@app.command("logout")
def logout():
    """Log out from the ticketing system"""
    try:
        if os.path.exists(TOKEN_FILE):
            os.remove(TOKEN_FILE)
        typer.echo("Logged out successfully")
    except Exception as e:
        typer.echo(f"Error logging out: {e}")
        raise typer.Exit(1)

if __name__ == "__main__":
    app()